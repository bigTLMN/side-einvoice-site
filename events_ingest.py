#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本機轉換事件寫入：驗證、流量分類、JSONL 日誌。"""
from __future__ import annotations

import collections
import ipaddress
import json
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

MAX_BODY_BYTES = 2048
BODY_READ_TIMEOUT = 5
MAX_DAILY_BYTES = 10 * 1024 * 1024
RETENTION_DAYS = 90
RATE_LIMIT_PER_MIN = 600
MAX_PATH_LEN = 200
MAX_REFERRER_HOST_LEN = 253

ALLOWED_EVENTS = frozenset(
    {
        "hero_cta_click",
        "tool_use",
        "tool_view",
        "template_download",
        "starter_kit_click",
        "service_cta_click",
        "contact_click",
        "article_tool_cta",
    }
)
TOOL_SLUGS = frozenset(
    {
        "ecpay-checkmacvalue",
        "ecpay-invoice-aes",
        "ecpay-invoice-request",
        "einvoice-payload",
        "newebpay-tradeinfo",
        "newebpay-tradesha",
        "webhook-inspector",
        "api-error-codes",
        "json-formatter",
        "url-encode-decode",
        "taiwan-taxid-carrier",
        "newebpay-mpg-crypto",
        "ecpay-einvoice-crypto",
        "taiwan-vat-calculator",
    }
)
TOOL_CODES = frozenset(
    {
        "cmv",
        "aes",
        "tradeinfo",
        "tradesha",
        "invreq",
        "webhook",
        "errcodes",
        "jsonfmt",
        "urlcodec",
        "invpayload",
        "taxid",
        "newebmpg",
        "ecinv",
        "vat",
    }
)
TOOL_TARGETS = TOOL_SLUGS | TOOL_CODES
ALLOWED_TARGETS = {
    "hero_cta_click": frozenset({"tools", "articles", "services"}),
    "tool_use": TOOL_TARGETS,
    "tool_view": TOOL_TARGETS,
    "template_download": frozenset({"code_copy"}),
    "starter_kit_click": frozenset({"starter_kit_anchor", "starter_kit_mailto"}),
    "service_cta_click": frozenset({"services_link", "offers_anchor"}),
    "contact_click": frozenset({"email", "line", "inquiry_copy", "inquiry_mail"}),
    "article_tool_cta": TOOL_SLUGS,
}
MAX_JSON_DEPTH = 8
SAFE_PATH_RE = re.compile(r"^/[A-Za-z0-9._~/-]*$")
EVENT_LOG_NAME_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.jsonl$")
HOST_RE = re.compile(
    r"^(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*"
    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$"
)
EMBEDDED_IPV4_RE = re.compile(r"(?<!\d)\d{1,3}[.-]\d{1,3}[.-]\d{1,3}[.-]\d{1,3}(?!\d)")
BOT_SUBSTRINGS = (
    "headlesschrome",
    "playwright",
    "puppeteer",
    "curl/",
    "wget",
    "python-urllib",
    "python-requests",
    "aiohttp",
    "go-http-client",
    "googlebot",
    "bingbot",
    "bot",
    "spider",
    "crawler",
    "slurp",
    "externalhit",
    "preview",
    "scan",
)
QA_UA_SUBSTRINGS = (
    "headlesschrome",
    "playwright",
    "puppeteer",
    "curl",
)
QA_SOURCE_ALLOWLIST = frozenset(
    {"qa_param", "session", "stored", "webdriver", "headless_ua"}
)
TRAFFIC_TYPES = frozenset({"public", "qa", "internal", "bot"})

_LOCK = threading.Lock()
_RATE_BUCKETS = {
    "public": collections.deque(),
    "internal": collections.deque(),
    "qa": collections.deque(),
    "bot": collections.deque(),
}
_DROP_COUNTS = {
    "rate_limited": 0,
    "daily_cap": 0,
    "write_error": 0,
    "rate_limited_public": 0,
    "rate_limited_internal": 0,
    "rate_limited_qa": 0,
    "rate_limited_bot": 0,
}
_LAST_DROP = threading.local()
_PAGE_PATHS = None
_PAGE_PATHS_LOCK = threading.Lock()
_LAST_CLEANUP_DAY = None
UNKNOWN_PATH = "/other"


def events_dir():
    override = os.environ.get("EINVOICE_EVENTS_DIR")
    if override:
        return override
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "events")


def reset_for_tests():
    global _PAGE_PATHS, _LAST_CLEANUP_DAY
    with _LOCK:
        for bucket in _RATE_BUCKETS.values():
            bucket.clear()
        for key in _DROP_COUNTS:
            _DROP_COUNTS[key] = 0
        _LAST_CLEANUP_DAY = None
    _LAST_DROP.reason = None
    with _PAGE_PATHS_LOCK:
        _PAGE_PATHS = None


def get_drop_stats():
    with _LOCK:
        return dict(_DROP_COUNTS)


def last_drop_reason():
    return getattr(_LAST_DROP, "reason", None)


def content_type_allowed(raw):
    if not raw:
        return False
    media = str(raw).split(";", 1)[0].strip().lower()
    return media in ("application/json", "text/plain")


def _header_present(headers, name):
    if headers is None:
        return False
    if hasattr(headers, "get_all"):
        values = headers.get_all(name)
        return bool(values)
    if hasattr(headers, "get"):
        return headers.get(name) is not None
    lowered = name.lower()
    for key in headers:
        if str(key).lower() == lowered:
            return True
    return False


def _header_value(headers, name):
    if headers is None:
        return ""
    if hasattr(headers, "get"):
        val = headers.get(name)
        return "" if val is None else str(val)
    lowered = name.lower()
    for key, val in headers.items():
        if str(key).lower() == lowered:
            return "" if val is None else str(val)
    return ""


def is_bot_ua(ua):
    lowered = (ua or "").lower()
    for token in BOT_SUBSTRINGS:
        if token in lowered:
            return True
    return False


def is_qa_ua(ua):
    lowered = (ua or "").lower()
    for token in QA_UA_SUBSTRINGS:
        if token in lowered:
            return True
    return False


def is_qa_header(headers):
    """X-QA-Traffic trimmed/lowercased '1' or 'true' marks QA. Never reads Cookie."""
    val = _header_value(headers, "X-QA-Traffic").strip().lower()
    return val in ("1", "true")


def _peer_scope(peer):
    if not peer:
        return None
    host = str(peer)
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    if "%" in host:
        host = host.split("%", 1)[0]
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return None
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if ip.is_loopback:
        return "loopback"
    if ip.is_private:
        return "lan"
    return None


def classify_traffic_details(headers, peer, client_internal=False, client_qa=False):
    """Return (traffic, is_internal, internal_reason, traffic_type).

    Legacy ``traffic`` stays in public/internal/bot for old readers:
    current classification is unchanged, except X-QA-Traffic and client
    ``qa`` map to internal. Headless/curl UAs keep legacy traffic ``bot``
    so existing bot tests still see ``traffic == "bot"``.
    ``traffic_type`` is public/qa/internal/bot and is public iff
    ``is_internal`` is False.
    Never reads Cookie.
    """
    ua = _header_value(headers, "User-Agent")
    qa_header = is_qa_header(headers)
    internal_test = _header_value(headers, "X-Internal-Test").strip() == "1"
    bot_ua = is_bot_ua(ua)
    qa_ua = is_qa_ua(ua)

    if qa_header:
        traffic_type, is_internal, reason = "qa", True, "qa_header"
    elif internal_test:
        traffic_type, is_internal, reason = "internal", True, "explicit_test"
    elif client_qa is True:
        traffic_type, is_internal, reason = "qa", True, "qa_client"
    elif client_internal is True:
        traffic_type, is_internal, reason = "internal", True, "client_flag"
    elif qa_ua:
        traffic_type, is_internal, reason = "qa", True, "bot_ua"
    elif bot_ua:
        traffic_type, is_internal, reason = "bot", True, "bot_ua"
    else:
        has_cf = _header_present(headers, "CF-Connecting-IP")
        scope = None if has_cf else _peer_scope(peer)
        if scope == "loopback":
            traffic_type, is_internal, reason = "internal", True, "loopback"
        elif scope == "lan":
            traffic_type, is_internal, reason = "internal", True, "lan"
        else:
            traffic_type, is_internal, reason = "public", False, None

    # Legacy traffic: original rules, plus QA header/client qa -> internal.
    # Bot UA still wins over a missing explicit internal/QA flag.
    if internal_test:
        traffic = "internal"
    elif client_internal is True or client_qa is True or qa_header:
        traffic = "internal"
    elif bot_ua:
        traffic = "bot"
    elif traffic_type == "internal":
        traffic = "internal"
    else:
        traffic = "public"

    if traffic_type == "public":
        is_internal = False
        reason = None
        traffic = "public"
    else:
        is_internal = True
        if traffic == "public":
            traffic = "internal"

    return traffic, is_internal, reason, traffic_type


def classify_traffic(headers, peer, client_internal=False, client_qa=False):
    """Return (traffic, is_internal, internal_reason). Never reads Cookie."""
    traffic, is_internal, reason, _traffic_type = classify_traffic_details(
        headers, peer, client_internal=client_internal, client_qa=client_qa
    )
    return traffic, is_internal, reason


def public_root():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "public")


def _scan_site_page_paths(root=None):
    """Collect real page paths from public/ directories that contain index.html."""
    base = root if root is not None else public_root()
    allowed = set()
    if not os.path.isdir(base):
        return frozenset(allowed)
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [name for name in dirnames if name not in (".", "..")]
        if "index.html" not in filenames:
            continue
        rel = os.path.relpath(dirpath, base)
        if rel in (".", ""):
            allowed.add("/")
            continue
        url = "/" + rel.replace(os.sep, "/") + "/"
        allowed.add(url)
    return frozenset(allowed)


def site_page_paths():
    """Scan public/ once per process and cache the allowlist."""
    global _PAGE_PATHS
    cached = _PAGE_PATHS
    if cached is not None:
        return cached
    with _PAGE_PATHS_LOCK:
        if _PAGE_PATHS is None:
            _PAGE_PATHS = _scan_site_page_paths()
        return _PAGE_PATHS


def _sanitize_path(raw):
    if not isinstance(raw, str) or not raw:
        return None
    text = raw.strip()
    if "://" in text or text.startswith("//"):
        try:
            text = urlsplit(text).path or ""
        except ValueError:
            return None
    else:
        text = text.split("#", 1)[0].split("?", 1)[0]
    if not text.startswith("/"):
        return None
    if len(text) > MAX_PATH_LEN:
        return None
    if not SAFE_PATH_RE.match(text):
        return None
    if any(seg == ".." for seg in text.split("/")):
        return None
    return text or None


def _canonical_site_page_path(text):
    allowed = site_page_paths()
    if text in allowed:
        return text
    if text != "/" and not text.endswith("/"):
        with_slash = text + "/"
        if with_slash in allowed:
            return with_slash
    return None


def normalize_path(raw):
    """Record a path only when it is a real site page; otherwise '/other'."""
    text = _sanitize_path(raw)
    if text is None:
        return UNKNOWN_PATH
    canonical = _canonical_site_page_path(text)
    if canonical is None:
        return UNKNOWN_PATH
    return canonical


def normalize_referrer_host(raw):
    if raw is None:
        return None
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    host = text
    if "://" in text or text.startswith("//") or "/" in text:
        candidate = text if "://" in text or text.startswith("//") else "http://" + text
        try:
            parsed = urlsplit(candidate)
        except ValueError:
            return None
        host = parsed.hostname or ""
    host = host.strip().lower().rstrip(".")
    if not host or len(host) > MAX_REFERRER_HOST_LEN:
        return None
    if _referrer_host_is_ip_or_numeric(host):
        return None
    if not HOST_RE.match(host):
        return None
    return host


def _label_is_hex_ip_form(label):
    if not label.startswith("0x"):
        return False
    rest = label[2:]
    if not rest:
        return True
    return all(ch in "0123456789abcdef" for ch in rest)


def _referrer_host_is_ip_or_numeric(host):
    candidate = host
    if candidate.startswith("[") and candidate.endswith("]") and len(candidate) > 2:
        candidate = candidate[1:-1]
    if candidate.isdigit() or _label_is_hex_ip_form(candidate):
        return True
    try:
        ipaddress.ip_address(candidate)
        return True
    except ValueError:
        pass
    labels = [part for part in candidate.split(".") if part != ""]
    for label in labels:
        if label.isdigit() or _label_is_hex_ip_form(label):
            return True
    if EMBEDDED_IPV4_RE.search(candidate):
        return True
    return False


def _json_exceeds_depth(obj, limit=MAX_JSON_DEPTH):
    stack = [(obj, 1)]
    while stack:
        cur, depth = stack.pop()
        if depth > limit:
            return True
        if isinstance(cur, dict):
            for val in cur.values():
                stack.append((val, depth + 1))
        elif isinstance(cur, list):
            for val in cur:
                stack.append((val, depth + 1))
    return False


def _reject_json_constant(name):
    raise ValueError("invalid JSON constant: %s" % name)


def parse_event_body(body):
    if not isinstance(body, (bytes, bytearray)):
        return None
    try:
        text = bytes(body).decode("utf-8")
    except UnicodeDecodeError:
        return None
    try:
        data = json.loads(text, parse_constant=_reject_json_constant)
    except (RecursionError, ValueError, json.JSONDecodeError):
        return None
    try:
        if not isinstance(data, dict):
            return None
        if _json_exceeds_depth(data):
            return None
        event = data.get("event")
        if not isinstance(event, str) or event not in ALLOWED_EVENTS:
            return None
        if "target" not in data:
            return None
        target = data.get("target")
        if not isinstance(target, str) or not target:
            return None
        if target not in ALLOWED_TARGETS.get(event, ()):
            return None
        if "path" in data:
            path = normalize_path(data.get("path"))
        else:
            path = UNKNOWN_PATH
        referrer = None
        if "referrer_host" in data:
            referrer = normalize_referrer_host(data.get("referrer_host"))
        internal = data.get("internal") is True
        parsed = {
            "event": event,
            "target": target,
            "path": path,
            "referrer_host": referrer,
            "internal": internal,
            "qa": data.get("qa") is True,
        }
        qa_source = data.get("qa_source")
        if isinstance(qa_source, str) and qa_source in QA_SOURCE_ALLOWLIST:
            parsed["qa_source"] = qa_source
        return parsed
    except (RecursionError, ValueError, TypeError):
        return None


def build_log_record(parsed, traffic, is_internal, reason, traffic_type=None):
    rec = {
        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "event": parsed["event"],
        "target": parsed.get("target") or "",
        "path": parsed.get("path") or "/",
        "traffic": traffic,
        "traffic_type": traffic_type if traffic_type in TRAFFIC_TYPES else (
            "public" if not is_internal else (traffic if traffic in ("internal", "bot") else "internal")
        ),
        "is_internal": bool(is_internal),
        "internal_reason": reason,
    }
    host = parsed.get("referrer_host")
    if host:
        rec["referrer_host"] = host
    qa_source = parsed.get("qa_source")
    if isinstance(qa_source, str) and qa_source in QA_SOURCE_ALLOWLIST:
        rec["qa_source"] = qa_source
    return rec


def _ensure_dir(path):
    os.makedirs(path, mode=0o700, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass


def _rate_bucket(record):
    if not isinstance(record, dict):
        return "public"
    for key in ("traffic_type", "traffic"):
        raw = record.get(key)
        if isinstance(raw, str):
            token = raw.strip().lower()
            if token in TRAFFIC_TYPES:
                return token
    if record.get("is_internal"):
        return "internal"
    return "public"


def _rate_allow(bucket):
    now = time.monotonic()
    cutoff = now - 60.0
    times = _RATE_BUCKETS.get(bucket)
    if times is None:
        times = _RATE_BUCKETS["public"]
        bucket = "public"
    while times and times[0] < cutoff:
        times.popleft()
    if len(times) >= RATE_LIMIT_PER_MIN:
        return False
    times.append(now)
    return True


def _note_drop(kind, bucket=None):
    _DROP_COUNTS[kind] = _DROP_COUNTS.get(kind, 0) + 1
    if kind == "rate_limited" and bucket in TRAFFIC_TYPES:
        key = "rate_limited_" + bucket
        _DROP_COUNTS[key] = _DROP_COUNTS.get(key, 0) + 1
    _LAST_DROP.reason = kind


def _cleanup_expired_event_logs(directory):
    """Delete YYYY-MM-DD.jsonl files older than RETENTION_DAYS. Silent on failure."""
    global _LAST_CLEANUP_DAY
    today = datetime.now(timezone.utc).date()
    today_key = today.isoformat()
    if _LAST_CLEANUP_DAY == today_key:
        return
    _LAST_CLEANUP_DAY = today_key
    try:
        cutoff = today - timedelta(days=RETENTION_DAYS)
        for name in os.listdir(directory):
            match = EVENT_LOG_NAME_RE.match(name)
            if not match:
                continue
            try:
                file_day = datetime.strptime(match.group(1), "%Y-%m-%d").date()
            except ValueError:
                continue
            if file_day >= cutoff:
                continue
            path = os.path.join(directory, name)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass
    except Exception:
        pass


def append_event_with_status(record):
    """Append one JSONL row. Return 'ok', 'rate_limited', or 'daily_cap'."""
    _LAST_DROP.reason = None
    directory = events_dir()
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    path = os.path.join(directory, day + ".jsonl")
    line = json.dumps(record, ensure_ascii=True, separators=(",", ":")) + "\n"
    encoded = line.encode("utf-8")
    bucket = _rate_bucket(record)
    with _LOCK:
        if not _rate_allow(bucket):
            _note_drop("rate_limited", bucket)
            return "rate_limited"
        _ensure_dir(directory)
        try:
            _cleanup_expired_event_logs(directory)
        except Exception:
            pass
        try:
            size = os.path.getsize(path)
        except OSError:
            size = 0
        if size >= MAX_DAILY_BYTES or size + len(encoded) > MAX_DAILY_BYTES:
            _note_drop("daily_cap")
            return "daily_cap"
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
        try:
            fd = os.open(path, flags, 0o600)
            try:
                os.write(fd, encoded)
            finally:
                os.close(fd)
        except OSError:
            _DROP_COUNTS["write_error"] = _DROP_COUNTS.get("write_error", 0) + 1
            raise
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        _LAST_DROP.reason = None
        return "ok"


def append_event(record):
    """Append one JSONL row. Over-limit or size-capped writes are dropped."""
    return append_event_with_status(record) == "ok"
