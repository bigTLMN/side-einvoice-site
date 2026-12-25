#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本機轉換事件寫入：驗證、流量分類、JSONL 日誌。"""
from __future__ import annotations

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
}
MAX_JSON_DEPTH = 8
SAFE_PATH_RE = re.compile(r"^/[A-Za-z0-9._~/-]*$")
EVENT_LOG_NAME_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.jsonl$")
HOST_RE = re.compile(
    r"^(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*"
    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$"
)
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

_LOCK = threading.Lock()
_RATE_TIMES = []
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
        _RATE_TIMES[:] = []
        _LAST_CLEANUP_DAY = None
    with _PAGE_PATHS_LOCK:
        _PAGE_PATHS = None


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


def classify_traffic(headers, peer, client_internal=False):
    """Return (traffic, is_internal, internal_reason). Never reads Cookie."""
    internal_test = _header_value(headers, "X-Internal-Test").strip()
    if internal_test == "1":
        return "internal", True, "explicit_test"
    if client_internal is True:
        return "internal", True, "client_flag"
    if is_bot_ua(_header_value(headers, "User-Agent")):
        return "bot", True, "bot_ua"
    has_cf = _header_present(headers, "CF-Connecting-IP")
    if not has_cf:
        scope = _peer_scope(peer)
        if scope == "loopback":
            return "internal", True, "loopback"
        if scope == "lan":
            return "internal", True, "lan"
    return "public", False, None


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
    if labels and labels[-1].isdigit():
        return True
    for label in labels:
        if _label_is_hex_ip_form(label):
            return True
    if labels and all(label.isdigit() or _label_is_hex_ip_form(label) for label in labels):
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
        return {
            "event": event,
            "target": target,
            "path": path,
            "referrer_host": referrer,
            "internal": internal,
        }
    except (RecursionError, ValueError, TypeError):
        return None


def build_log_record(parsed, traffic, is_internal, reason):
    rec = {
        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "event": parsed["event"],
        "target": parsed.get("target") or "",
        "path": parsed.get("path") or "/",
        "traffic": traffic,
        "is_internal": bool(is_internal),
        "internal_reason": reason,
    }
    host = parsed.get("referrer_host")
    if host:
        rec["referrer_host"] = host
    return rec


def _ensure_dir(path):
    os.makedirs(path, mode=0o700, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass


def _rate_allow():
    now = time.monotonic()
    cutoff = now - 60.0
    while _RATE_TIMES and _RATE_TIMES[0] < cutoff:
        _RATE_TIMES.pop(0)
    if len(_RATE_TIMES) >= RATE_LIMIT_PER_MIN:
        return False
    _RATE_TIMES.append(now)
    return True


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


def append_event(record):
    """Append one JSONL row. Over-limit or size-capped writes are dropped."""
    directory = events_dir()
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    path = os.path.join(directory, day + ".jsonl")
    line = json.dumps(record, ensure_ascii=True, separators=(",", ":")) + "\n"
    encoded = line.encode("utf-8")
    with _LOCK:
        if not _rate_allow():
            return False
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
            return False
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
        fd = os.open(path, flags, 0o600)
        try:
            os.write(fd, encoded)
        finally:
            os.close(fd)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        return True
