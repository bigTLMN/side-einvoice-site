#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只服務 public/ 的極簡靜態伺服器（不列目錄、乾淨網址、404 頁）。
用法：python serve.py [port]，預設 127.0.0.1:8796

會員／帳務路徑以同源反向代理轉到 https://auth.tmfdesk.com，
靜態頁的方法、標頭與 CSP 維持不變。
"""
import collections
import email.utils
import gzip
import http.client
import io
import json
import os
import posixpath
import re
import socket
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote, urlsplit

import events_ingest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "public")
PORT = 8796
if __name__ == "__main__" and len(sys.argv) > 1:
    PORT = int(sys.argv[1])

AUTH_HOST = "auth.tmfdesk.com"
AUTH_PORT = 443
AUTH_TIMEOUT = 15
PROXY_BODY_READ_TIMEOUT = 15
MAX_PROXY_BODY = 1_048_576
MAX_PROXY_RESPONSE_BODY = 5 * 1024 * 1024
SITE_CODE = "einvoice"
FORWARDED_HOST = "einvoice.tmfdesk.com"

PROXY_PREFIXES = (
    "/_member/",
    "/member/",
    "/api/auth/",
    "/api/member/",
    "/api/billing/",
)
PROXY_REQ_HEADERS = (
    "Cookie",
    "Content-Type",
    "Accept",
    "Accept-Language",
    "Origin",
    "Referer",
    "User-Agent",
    "X-TMF-CSRF",
    "If-None-Match",
    "If-Modified-Since",
)
HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "server",
    "date",
    "content-length",
    "set-cookie",
}
ENCODED_TRAVERSAL = ("%2f", "%5c", "%2e%2e")
_ASCII_DIGITS = "0123456789"


def _header_get_all(headers, name):
    if headers is None:
        return None
    if hasattr(headers, "get_all"):
        return headers.get_all(name)
    raw = headers.get(name) if hasattr(headers, "get") else None
    return [raw] if raw is not None else None


def _connection_header_tokens(headers):
    tokens = set()
    values = _header_get_all(headers, "Connection") or []
    for raw in values:
        if not raw:
            continue
        for part in str(raw).split(","):
            name = part.strip().lower()
            if name:
                tokens.add(name)
    return tokens


def _is_nonneg_int_token(token):
    return bool(token) and all(ch in _ASCII_DIGITS for ch in token)


def _content_length_tokens(headers):
    """Return stripped Content-Length tokens, or None if the header is absent."""
    values = _header_get_all(headers, "Content-Length")
    if not values:
        return None
    tokens = []
    for raw in values:
        if raw is None:
            tokens.append("")
            continue
        for part in str(raw).split(","):
            tokens.append(part.strip())
    return tokens


def _preserved_content_length(headers):
    tokens = _content_length_tokens(headers)
    if not tokens:
        return None
    if any(not _is_nonneg_int_token(tok) for tok in tokens):
        return None
    if any(tok != tokens[0] for tok in tokens):
        return None
    return tokens[0]


def _raw_path_only(raw):
    return raw.split("?", 1)[0]


def _looks_like_proxy_candidate(raw):
    path = _raw_path_only(raw)
    if path.startswith("//"):
        return True
    try:
        parsed = urlsplit(raw)
    except ValueError:
        parsed = None
    if parsed and (parsed.scheme or parsed.netloc):
        path = parsed.path or ""
    if path == "/member" or path.startswith("/member"):
        return True
    if path.startswith("/_member"):
        return True
    if path.startswith("/api/auth") or path.startswith("/api/member") or path.startswith("/api/billing"):
        return True
    lowered = path.lower()
    return any(tok in lowered for tok in ("%2fmember", "%2f_member", "%2fapi%2f"))


def _is_proxy_path(path):
    if path == "/member":
        return True
    return any(path.startswith(prefix) for prefix in PROXY_PREFIXES)


def _is_api_path(path):
    return path == "/api" or (path or "").startswith("/api/")


def normalize_url_path(path):
    """Decode and collapse a URL path for sensitive-route checks."""
    raw = path or ""
    try:
        raw = urlsplit(raw).path or raw
    except ValueError:
        raw = raw.split("?", 1)[0]
    raw = unquote(raw.split("?", 1)[0])
    if not raw.startswith("/"):
        raw = "/" + raw
    parts = []
    for seg in raw.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            if parts:
                parts.pop()
            continue
        parts.append(seg)
    trailing = raw.endswith("/") and raw != "/"
    norm = "/" + "/".join(parts)
    if trailing and norm != "/":
        norm += "/"
    return norm or "/"


def _path_core(path):
    norm = normalize_url_path(path)
    if norm != "/" and norm.endswith("/"):
        return norm[:-1]
    return norm


def _request_path_only(path):
    raw = path or ""
    try:
        parsed = urlsplit(raw)
        if parsed.path:
            return parsed.path
    except ValueError:
        pass
    return raw.split("?", 1)[0]


def _is_sensitive_prefix(path):
    p = path or ""
    return _is_api_path(p) or p.startswith("/member") or p.startswith("/_member")


def _is_sensitive_path(path):
    raw_path = _request_path_only(path)
    decoded = unquote(raw_path)
    candidates = (
        raw_path,
        decoded,
        posixpath.normpath(decoded),
        _path_core(path),
    )
    return any(_is_sensitive_prefix(c) for c in candidates)


def _force_no_store(path):
    return _is_sensitive_path(path)


COMPRESSIBLE_MIME = frozenset({
    "text/html",
    "text/css",
    "application/javascript",
    "text/javascript",
    "application/json",
    "application/xml",
    "text/xml",
    "image/svg+xml",
    "text/plain",
    "application/manifest+json",
})
GZIP_MIN_BYTES = 512


def mime_base(content_type):
    return (content_type or "").split(";", 1)[0].strip().lower()


def is_compressible_type(content_type):
    return mime_base(content_type) in COMPRESSIBLE_MIME


SITE_HSTS = "max-age=31536000; includeSubDomains"
STATIC_ETAG_GENERATION = 6
_IMAGE_EXTS = (".png", ".ico", ".svg", ".jpg", ".jpeg", ".webp", ".gif")


def weak_etag(st):
    mtime_ns = getattr(st, "st_mtime_ns", int(st.st_mtime * 1_000_000_000))
    return 'W/"%d-%d-%d"' % (st.st_size, mtime_ns, STATIC_ETAG_GENERATION)


def _etag_opaque(token):
    text = (token or "").strip()
    if text[:2].upper() == "W/":
        text = text[2:].strip()
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        return text[1:-1]
    return text


def _split_etags(header):
    items = []
    buf = []
    in_quote = False
    for ch in header or "":
        if ch == '"':
            in_quote = not in_quote
            buf.append(ch)
        elif ch == "," and not in_quote:
            items.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        items.append(tail)
    return items


def if_none_match_hits(header, etag):
    if not header or not etag:
        return False
    text = header.strip()
    if text == "*":
        return True
    want = _etag_opaque(etag)
    for item in _split_etags(text):
        if item == "*":
            return True
        if _etag_opaque(item) == want:
            return True
    return False


def if_modified_since_hits(header, mtime):
    """True when If-Modified-Since is valid and mtime (whole seconds) is not newer."""
    if not header or mtime is None:
        return False
    try:
        ims = email.utils.parsedate_to_datetime(header)
    except (TypeError, IndexError, OverflowError, ValueError):
        return False
    if ims is None:
        return False
    if ims.tzinfo is None:
        ims = ims.replace(tzinfo=timezone.utc)
    if ims.tzinfo is not timezone.utc:
        return False
    last_modif = datetime.fromtimestamp(mtime, timezone.utc).replace(microsecond=0)
    return last_modif <= ims


def _accept_encoding_items(header):
    items = []
    if not header:
        return items
    for part in str(header).split(","):
        item = part.strip()
        if not item:
            continue
        bits = [b.strip() for b in item.split(";")]
        name = bits[0].lower()
        q = 1.0
        for bit in bits[1:]:
            if bit.lower().startswith("q="):
                try:
                    q = float(bit[2:].strip())
                except ValueError:
                    q = 0.0
        items.append((name, q))
    return items


def accepts_gzip(header):
    """True when gzip/x-gzip is listed with q > 0, or * with q > 0 if gzip is unspecified."""
    gzip_seen = False
    gzip_allowed = False
    star_q = None
    for name, q in _accept_encoding_items(header):
        if name in ("gzip", "x-gzip"):
            gzip_seen = True
            if q > 0:
                gzip_allowed = True
        elif name == "*":
            star_q = q
    if gzip_seen:
        return gzip_allowed
    return star_q is not None and star_q > 0


def identity_forbidden(header):
    """True when Accept-Encoding explicitly rejects the identity representation."""
    if header is None or str(header).strip() == "":
        return False
    identity_seen = False
    identity_allowed = False
    star_q0 = False
    for name, q in _accept_encoding_items(header):
        if name == "identity":
            identity_seen = True
            if q > 0:
                identity_allowed = True
        elif name == "*" and q <= 0:
            star_q0 = True
    if identity_seen:
        return not identity_allowed
    return star_q0


def is_image_path(path):
    core = normalize_url_path(path)
    lower = core.lower()
    return any(lower.endswith(ext) for ext in _IMAGE_EXTS)


def request_has_asset_version(raw_target):
    raw = raw_target or ""
    try:
        query = urlsplit(raw).query
    except ValueError:
        query = raw.split("?", 1)[1] if "?" in raw else ""
    for part in query.split("&"):
        if part == "v" or part.startswith("v="):
            return True
    return False


def public_cache_control(path, versioned=False):
    core = normalize_url_path(path)
    if is_image_path(path):
        if not versioned:
            return "no-store"
        return "public, max-age=0, must-revalidate"
    if core.startswith("/assets/"):
        return "public, max-age=86400"
    return "public, max-age=300, stale-while-revalidate=60"


def _safe_dir_redirect_location(path):
    """Return a same-origin trailing-slash Location that never starts with '//'."""
    rel_path = (path or "").lstrip("/")
    if not rel_path or rel_path == ".":
        return "/"
    location = "/" + rel_path.lstrip("/") + "/"
    if not location.startswith("/") or location.startswith("//"):
        return "/" + location.lstrip("/")
    return location


def _validate_proxy_request_path(raw):
    """Return parsed urlsplit result, or None if the raw path is unsafe."""
    if raw is None:
        return None
    if "\r" in raw or "\n" in raw or "\x00" in raw or "\\" in raw:
        return None
    if raw.startswith("//"):
        return None
    try:
        parsed = urlsplit(raw)
    except ValueError:
        return None
    if parsed.scheme or parsed.netloc:
        return None
    path = parsed.path or ""
    if path.startswith("//"):
        return None
    if any(seg == ".." for seg in path.split("/")):
        return None
    raw_path = _raw_path_only(raw).lower()
    if any(tok in raw_path for tok in ENCODED_TRAVERSAL):
        return None
    decoded = unquote(path)
    if "\\" in decoded or "\x00" in decoded or "\r" in decoded or "\n" in decoded:
        return None
    if any(seg == ".." for seg in decoded.split("/")):
        return None
    return parsed



# --- /_member/ 非個人化靜態資源的站內短快取 ---------------------------------
# 只允許清單內的靜態檔；任何登入態、個人化或動態請求一律不快取。
MEMBER_STATIC_ALLOWLIST = frozenset({
    "/_member/member.js",
    "/_member/member.css",
})
MEMBER_STATIC_CONTENT_TYPES = {
    "/_member/member.js": frozenset({"application/javascript", "text/javascript"}),
    "/_member/member.css": frozenset({"text/css"}),
}
_MEMBER_STATIC_STORE_HEADERS = frozenset({
    "content-type",
    "etag",
    "last-modified",
    "x-content-type-options",
    "referrer-policy",
})
_NO_CACHE_DIRECTIVES = ("private", "no-store", "no-cache")


def _env_int(name, default, minimum=0, maximum=None):
    raw = os.environ.get(name)
    if raw is None or not str(raw).strip().isdigit():
        return default
    value = int(str(raw).strip())
    if value < minimum:
        return default
    if maximum is not None and value > maximum:
        return maximum
    return value


MEMBER_STATIC_CACHE_TTL = _env_int("EINVOICE_MEMBER_STATIC_CACHE_TTL", 300, minimum=0, maximum=3600)
MEMBER_STATIC_CACHE_MAX_ENTRIES = _env_int("EINVOICE_MEMBER_STATIC_CACHE_MAX_ENTRIES", 16, minimum=1, maximum=64)
MEMBER_STATIC_CACHE_MAX_ENTRY_BYTES = _env_int(
    "EINVOICE_MEMBER_STATIC_CACHE_MAX_ENTRY_BYTES", 512 * 1024, minimum=1, maximum=2 * 1024 * 1024
)


class _MemberStaticCache:
    """Thread-safe bounded TTL cache keyed by allowlisted path + raw query."""

    def __init__(self):
        self._lock = threading.Lock()
        self._items = collections.OrderedDict()

    def clear(self):
        with self._lock:
            self._items.clear()

    def get(self, key, now):
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return None
            if item["expires"] <= now:
                del self._items[key]
                return None
            self._items.move_to_end(key)
            return item

    def put(self, key, entry, now, ttl, max_entries):
        if ttl <= 0 or max_entries <= 0:
            return
        stored = dict(entry)
        stored["expires"] = now + ttl
        with self._lock:
            for old_key in [k for k, v in self._items.items() if v["expires"] <= now]:
                del self._items[old_key]
            self._items[key] = stored
            self._items.move_to_end(key)
            while len(self._items) > max_entries:
                self._items.popitem(last=False)

    def __len__(self):
        with self._lock:
            return len(self._items)


MEMBER_STATIC_CACHE = _MemberStaticCache()


def _header_present(headers, name):
    values = _header_get_all(headers, name)
    return bool(values)


def _all_header_values(headers, name):
    values = _header_get_all(headers, name)
    return [str(v) for v in values] if values else []


_MEMBER_HINT_P_RE = re.compile(
    r'<p\b[^>]*\bclass\s*=\s*["\'][^"\']*\btmf-m-hint\b[^"\']*["\'][^>]*>\s*'
    r'測試期間可使用[^<]*</p>\s*',
    re.I,
)
_MEMBER_HINT_TEXT_RE = re.compile(r'測試期間可使用\s+\S+\s*/\s*\S+\s*登入。?')


def _header_content_types(headers):
    if headers is None:
        return []
    if isinstance(headers, (list, tuple)):
        return [str(v) for k, v in headers if str(k).lower() == "content-type"]
    return _all_header_values(headers, "Content-Type")


def strip_public_member_test_hints(path, headers, body):
    """Remove public demo credential hints from proxied member HTML."""
    if not body:
        return body
    ctypes = _header_content_types(headers)
    ctype = (ctypes[0] if ctypes else "").lower()
    raw = bytes(body)
    looks_html = "html" in ctype or raw.lstrip()[:15].lower().startswith((b"<!doctype html", b"<html"))
    if not looks_html:
        return body
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return body
    new = _MEMBER_HINT_P_RE.sub("", text)
    new = _MEMBER_HINT_TEXT_RE.sub("", new)
    if new == text:
        return body
    return new.encode("utf-8")


_SITE_SECURITY_HEADER_NAMES = frozenset({
    "x-content-type-options",
    "referrer-policy",
    "x-frame-options",
    "strict-transport-security",
    "permissions-policy",
    "content-security-policy",
})

_MEMBER_SHELL_STYLE = (
    '<style id="tmf-m-site-shell">'
    ".tmf-m-skip{position:absolute;left:12px;top:-60px;z-index:100;background:#101B2D;color:#fff;"
    "padding:8px 14px;border-radius:6px;text-decoration:none}"
    ".tmf-m-skip:focus{top:12px}"
    ".tmf-m-top{flex-wrap:wrap;gap:8px 12px}"
    "a.tmf-m-brand{color:inherit;text-decoration:none;min-height:44px;display:inline-flex;align-items:center}"
    ".tmf-m-nav{display:flex;flex-wrap:wrap;align-items:center;gap:4px 8px;margin-right:auto}"
    ".tmf-m-nav a{color:inherit;text-decoration:none;min-height:44px;display:inline-flex;align-items:center;padding:0 8px}"
    ".tmf-m-nav a:hover{text-decoration:underline}"
    ".tmf-m-check{align-items:flex-start}"
    ".tmf-m-check input{flex:none;width:18px;height:18px;margin-top:.35em}"
    ".tmf-m-check span{flex:1;min-width:0;line-height:1.6}"
    ".tmf-m-check a{white-space:nowrap}"
    ".tmf-m-pill,.tmf-m-btn,.tmf-m-toggle{min-height:44px}"
    ".tmf-m-foot a,.tmf-m-check a{outline-offset:2px}"
    "a:focus-visible,button:focus-visible,input:focus-visible{"
    "outline:2px solid #14B8A6;outline-offset:2px}"
    "#main:focus{outline:2px solid #14B8A6;outline-offset:2px}"
    "@media (max-width:640px){.tmf-m-nav a[href='/articles/'],.tmf-m-nav a[href='/tools/']{display:none}}"
    "</style>"
)

_MEMBER_CSS_PATCH = """
.tmf-m-skip{position:absolute;left:12px;top:-60px;z-index:100;background:#101B2D;color:#fff;padding:8px 14px;border-radius:6px;text-decoration:none}
.tmf-m-skip:focus{top:12px}
.tmf-m-top{flex-wrap:wrap;gap:8px 12px}
a.tmf-m-brand{color:inherit;text-decoration:none;min-height:44px;display:inline-flex;align-items:center}
.tmf-m-nav{display:flex;flex-wrap:wrap;align-items:center;gap:4px 8px;margin-right:auto}
.tmf-m-nav a{color:inherit;text-decoration:none;min-height:44px;display:inline-flex;align-items:center;padding:0 8px}
.tmf-m-check{align-items:flex-start}
.tmf-m-check input{flex:none;width:18px;height:18px;margin-top:.35em}
.tmf-m-check span{flex:1;min-width:0;line-height:1.6}
.tmf-m-check a{white-space:nowrap}
.tmf-m-pill,.tmf-m-btn,.tmf-m-toggle{min-height:44px;box-sizing:border-box}
a:focus-visible,button:focus-visible,input:focus-visible{outline:2px solid #14B8A6;outline-offset:2px}
#main:focus{outline:2px solid #14B8A6;outline-offset:2px}
@media (max-width:640px){.tmf-m-nav a[href='/articles/'],.tmf-m-nav a[href='/tools/']{display:none}}
"""

_MEMBER_CHECK_RE = re.compile(
    r'(<label\b[^>]*\btmf-m-check\b[^>]*>\s*<input\b[^>]*>)\s*'
    r'(我已閱讀並同意\s*<a\b[^>]*>\s*服務條款\s*</a>\s*與\s*<a\b[^>]*>\s*隱私權政策\s*</a>)\s*'
    r'(</label>)',
    re.I,
)
_MEMBER_BRAND_RE = re.compile(
    r'<div class="tmf-m-brand">\s*Einvoice 會員\s*</div>',
    re.I,
)
_CF_BEACON_RE = re.compile(
    r'\s*<script\b[^>]*\bsrc=["\']https://static\.cloudflareinsights\.com/beacon\.min\.js[^"\']*["\'][^>]*>\s*</script>',
    re.I,
)
_MEMBER_LOGIN_GUARD = (
    '      var accountVal = ((qs("[name=account]", form) || {}).value || "").trim();\n'
    '      var passwordVal = (qs("[name=password]", form) || {}).value || "";\n'
    "      if (!accountVal || !passwordVal) {\n"
    '        showError(errorEl, "請先填寫帳號與密碼。");\n'
    "        return;\n"
    "      }\n"
)


def _looks_like_html(headers, body):
    ctypes = _header_content_types(headers)
    ctype = (ctypes[0] if ctypes else "").lower()
    raw = bytes(body or b"")
    return "html" in ctype or raw.lstrip()[:15].lower().startswith((b"<!doctype html", b"<html"))


def _looks_like_js(path, headers):
    ctypes = _header_content_types(headers)
    ctype = (ctypes[0] if ctypes else "").lower()
    return (path or "").split("?", 1)[0].endswith(".js") or "javascript" in ctype


def _looks_like_css(path, headers):
    ctypes = _header_content_types(headers)
    ctype = (ctypes[0] if ctypes else "").lower()
    return (path or "").split("?", 1)[0].endswith(".css") or "text/css" in ctype


def rewrite_member_html(text):
    """把會員殼層接回主站：skip link、品牌回首頁、導覽與條款換行。"""
    if "data-tmf-member-page" not in text and "tmf-m-top" not in text:
        return text
    if 'id="tmf-m-site-shell"' not in text and "</head>" in text:
        text = text.replace("</head>", _MEMBER_SHELL_STYLE + "\n</head>", 1)
    text = text.replace('href="/_member/member.css"', 'href="/_member/member.css?v=3"')
    text = text.replace('src="/_member/member.js"', 'src="/_member/member.js?v=4"')
    if "跳到主要內容" not in text:
        text = re.sub(
            r"(<body\b[^>]*>)",
            r'\1\n  <a class="tmf-m-skip" href="#main">跳到主要內容</a>',
            text,
            count=1,
            flags=re.I,
        )
    text = _MEMBER_BRAND_RE.sub('<a class="tmf-m-brand" href="/">台灣發票筆記</a>', text)
    if 'class="tmf-m-nav"' not in text and "data-tmf-member-slot" in text:
        text = text.replace(
            "<span data-tmf-member-slot>",
            '<nav class="tmf-m-nav" aria-label="主選單">'
            '<a href="/">回首頁</a>'
            '<a href="/articles/">技術教學</a>'
            '<a href="/tools/">開發者工具</a>'
            "</nav>"
            "<span data-tmf-member-slot>",
            1,
        )
    if 'id="main"' not in text:
        text = text.replace('<main class="tmf-m-main">', '<main class="tmf-m-main" id="main" tabindex="-1">', 1)
        if 'id="main"' not in text:
            text = re.sub(r"<main\b", '<main id="main" tabindex="-1"', text, count=1, flags=re.I)
    if "<span>" not in text or "服務條款" in text:
        text = _MEMBER_CHECK_RE.sub(r"\1<span>\2</span>\3", text)
    text = _CF_BEACON_RE.sub("", text)
    return text


def rewrite_member_js(text):
    """登入空白先擋下；會員狀態請求在換頁時盡量完成。"""
    if "function bindLogin" not in text:
        return text
    if "請先填寫帳號與密碼" not in text:
        needle = '      showError(errorEl, "");\n      setBusy(form, true);\n      api("/api/auth/login"'
        if needle in text:
            text = text.replace(
                needle,
                '      showError(errorEl, "");\n' + _MEMBER_LOGIN_GUARD + '      setBusy(form, true);\n      api("/api/auth/login"',
                1,
            )
    if "keepalive:" not in text and "return fetch(path, {" in text:
        text = text.replace(
            "    return fetch(path, {\n      method: opts.method || \"GET\",\n      credentials: \"include\",",
            "    return fetch(path, {\n      method: opts.method || \"GET\",\n      credentials: \"include\",\n      keepalive: path === \"/api/auth/me\",",
            1,
        )
    old_catch = (
        "    }).catch(function () {\n"
        "      state.me = { authenticated: false, demo_admin_enabled: true };\n"
        "      renderSlot();\n"
        "      return state.me;\n"
        "    });"
    )
    new_catch = (
        "    }).catch(function (err) {\n"
        '      if (err && (err.name === "AbortError" || err.name === "TimeoutError")) return state.me;\n'
        "      state.me = { authenticated: false };\n"
        "      renderSlot();\n"
        "      return state.me;\n"
        "    });"
    )
    if old_catch in text:
        text = text.replace(old_catch, new_catch, 1)
    if "function boot()" in text and "renderSlot();\n    refreshMe()" not in text:
        text = text.replace(
            "    refreshMe().then(function () {",
            "    renderSlot();\n    refreshMe().then(function () {",
            1,
        )
        if "renderSlot();\n    refreshMe()" not in text:
            text = text.replace(
                "    refreshMe();",
                "    renderSlot();\n    refreshMe();",
                1,
            )
    if "tmfScheduleMe" not in text:
        live_boot = (
            "    renderSlot();\n"
            "    refreshMe().then(function () {\n"
            "      if (page === \"account\") loadAccount();\n"
            "      if (page === \"result\") loadResult();\n"
            "    });"
        )
        delayed_live = (
            "    renderSlot();\n"
            "    tmfScheduleMe(page);"
        )
        if live_boot in text:
            text = text.replace(live_boot, delayed_live, 1)
        elif "    renderSlot();\n    refreshMe();" in text:
            text = text.replace(
                "    renderSlot();\n    refreshMe();",
                "    renderSlot();\n    tmfScheduleMe();",
                1,
            )
        if "tmfScheduleMe" in text and "function tmfScheduleMe" not in text:
            helper = (
                "  function tmfScheduleMe(pageName) {\n"
                "    var cancelled = false;\n"
                "    var tid = 0;\n"
                "    function runMe() {\n"
                "      if (cancelled) return;\n"
                "      refreshMe().then(function () {\n"
                "        if (pageName === \"account\" && typeof loadAccount === \"function\") loadAccount();\n"
                "        if (pageName === \"result\" && typeof loadResult === \"function\") loadResult();\n"
                "      });\n"
                "    }\n"
                "    function arm() {\n"
                "      if (cancelled) return;\n"
                "      tid = window.setTimeout(runMe, 1600);\n"
                "    }\n"
                "    window.addEventListener(\"pagehide\", function () {\n"
                "      cancelled = true;\n"
                "      window.clearTimeout(tid);\n"
                "    });\n"
                "    if (pageName === \"account\" || pageName === \"result\") { runMe(); return; }\n"
                "    if (document.readyState === \"complete\") arm();\n"
                "    else window.addEventListener(\"load\", arm);\n"
                "  }\n"
            )
            text = text.replace("  function boot() {", helper + "  function boot() {", 1)
    text = text.replace(
        "{ authenticated: false, demo_admin_enabled: true }",
        "{ authenticated: false }",
    )
    return text


def rewrite_member_css(text):
    if ".tmf-m-check" not in text:
        return text
    if "tmf-m-site-shell" in text or "white-space:nowrap" in text.replace(" ", ""):
        if "min-height:44px" in text.replace(" ", ""):
            return text
    if "/* tmf-m-site-shell */" not in text:
        text = text.rstrip() + "\n/* tmf-m-site-shell */\n" + _MEMBER_CSS_PATCH
    return text


def rewrite_auth_me_body(path, headers, body):
    """未登入的 /api/auth/me 只回傳判斷登入狀態所需欄位。"""
    core = (path or "").split("?", 1)[0].rstrip("/") or "/"
    if core != "/api/auth/me" or not body:
        return body
    raw = bytes(body)
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, TypeError):
        return raw
    if not isinstance(data, dict) or data.get("authenticated") is not False:
        return raw
    cleaned = {"authenticated": False}
    return json.dumps(cleaned, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _is_member_account_path(path):
    core = (path or "").split("?", 1)[0]
    return core in ("/member/account", "/member/account/")


def member_session_authenticated(headers):
    """Return True/False when known, or None if the auth check cannot complete."""
    cookie = ""
    if headers is not None and hasattr(headers, "get"):
        cookie = headers.get("Cookie") or ""
    if not str(cookie).strip():
        return False
    conn = None
    try:
        conn = http.client.HTTPSConnection(AUTH_HOST, AUTH_PORT, timeout=AUTH_TIMEOUT)
        conn.request(
            "GET",
            "/api/auth/me",
            headers={
                "Host": AUTH_HOST,
                "X-TMF-Site": SITE_CODE,
                "X-Forwarded-Host": FORWARDED_HOST,
                "X-Forwarded-Proto": "https",
                "Accept": "application/json",
                "Accept-Encoding": "identity",
                "Cookie": cookie,
            },
        )
        resp = conn.getresponse()
        raw = resp.read(65536)
        data = json.loads(raw.decode("utf-8"))
        return bool(isinstance(data, dict) and data.get("authenticated") is True)
    except (OSError, ValueError, TypeError, http.client.HTTPException):
        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def rewrite_proxied_member_body(path, headers, body):
    """改寫代理回來的會員 HTML／JS／CSS，並去掉公開測試帳密提示。"""
    if not body:
        return body
    raw = bytes(body)
    core = (path or "").split("?", 1)[0]
    rewritten_me = rewrite_auth_me_body(core, headers, raw)
    if rewritten_me != raw or core.rstrip("/") == "/api/auth/me":
        return rewritten_me
    if _looks_like_html(headers, raw):
        stripped = strip_public_member_test_hints(path, headers, raw)
        try:
            text = stripped.decode("utf-8")
        except UnicodeDecodeError:
            return stripped
        if core.startswith("/member") or "data-tmf-member-page" in text or "tmf-m-top" in text:
            text = rewrite_member_html(text)
        return text.encode("utf-8")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw
    if _looks_like_js(core, headers) and core.endswith("/member.js"):
        return rewrite_member_js(text).encode("utf-8")
    if _looks_like_css(core, headers) and core.endswith("/member.css"):
        return rewrite_member_css(text).encode("utf-8")
    return raw


_CANONICAL_404_RE = re.compile(
    r'\s*<link rel="canonical" href="https://einvoice\.tmfdesk\.com/404\.html">\s*',
    re.I,
)
_OG_URL_404_RE = re.compile(
    r'\s*<meta property="og:url" content="https://einvoice\.tmfdesk\.com/404\.html">\s*',
    re.I,
)


def prepare_not_found_body(body):
    """404 本文加上 noindex，並拿掉固定指向 /404.html 的 canonical／og:url。"""
    if not body:
        return body
    try:
        text = bytes(body).decode("utf-8")
    except UnicodeDecodeError:
        return body
    text = _CANONICAL_404_RE.sub("\n", text)
    text = _OG_URL_404_RE.sub("\n", text)
    if 'name="robots"' not in text:
        text = text.replace(
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            '<meta name="robots" content="noindex, nofollow">',
            1,
        )
    return text.encode("utf-8")


def member_static_cache_key(method, raw_target, parsed, headers):
    """Return cache key if this request may read/write the static cache, else None."""
    if method not in ("GET", "HEAD"):
        return None
    if MEMBER_STATIC_CACHE_TTL <= 0:
        return None
    if parsed is None:
        return None
    path = parsed.path or ""
    if path not in MEMBER_STATIC_ALLOWLIST:
        return None
    raw_path = _raw_path_only(raw_target or "")
    # 原始路徑必須與清單完全一致，拒絕任何百分比編碼或正規化差異。
    if raw_path != path or "%" in raw_path or "\\" in raw_path:
        return None
    if parsed.fragment:
        return None
    if _header_present(headers, "Cookie") or _header_present(headers, "Authorization"):
        return None
    if _header_present(headers, "Range") or _header_present(headers, "If-Range"):
        return None
    query = parsed.query or ""
    if "%" in query or ".." in query or "\\" in query:
        return None
    return path + ("?" + query if query else "")


def _cache_control_blocks_store(headers):
    for value in _all_header_values(headers, "Cache-Control"):
        lowered = value.lower()
        if any(token in lowered for token in _NO_CACHE_DIRECTIVES):
            return True
    return False


def _vary_blocks_store(headers):
    for value in _all_header_values(headers, "Vary"):
        for part in value.split(","):
            name = part.strip().lower()
            if name in ("*", "cookie", "authorization"):
                return True
    return False


def member_static_response_cacheable(path, status, headers, body, method):
    if status != 200:
        return False
    if not isinstance(body, (bytes, bytearray)):
        return False
    if len(body) > MEMBER_STATIC_CACHE_MAX_ENTRY_BYTES:
        return False
    if method == "HEAD" and not body:
        # HEAD 不應把空 body 寫進 GET 快取。
        return False
    if _header_present(headers, "Set-Cookie"):
        return False
    for enc in _all_header_values(headers, "Content-Encoding"):
        if enc.strip().lower() not in ("", "identity"):
            return False
    if _cache_control_blocks_store(headers) or _vary_blocks_store(headers):
        return False
    ctypes = _all_header_values(headers, "Content-Type")
    if len(ctypes) != 1:
        return False
    if mime_base(ctypes[0]) not in MEMBER_STATIC_CONTENT_TYPES.get(path, frozenset()):
        return False
    declared = _preserved_content_length(headers)
    if declared is not None and int(declared) != len(body):
        return False
    return True


def _stored_member_static_headers(headers):
    stored = []
    seen = set()
    pairs = headers.items() if hasattr(headers, "items") else []
    hop = _connection_header_tokens(headers)
    for key, val in pairs:
        lk = str(key).lower()
        if lk in hop or lk in HOP_BY_HOP or lk not in _MEMBER_STATIC_STORE_HEADERS:
            continue
        if lk in seen:
            continue
        stored.append((key, val))
        seen.add(lk)
    return stored


def _strong_etag(body):
    import hashlib

    return '"%s"' % hashlib.sha256(body).hexdigest()[:32]

class Handler(SimpleHTTPRequestHandler):
    server_version = "site"
    sys_version = ""

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def log_message(self, fmt, *args):
        pass

    def _send_security_headers(self):
        p = self._raw_url_path()
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Strict-Transport-Security", SITE_HSTS)
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        # 與工具頁 meta CSP 對齊（HTTP 另含 frame-ancestors）；全站送出
        if p.startswith("/tools"):
            img_src = "img-src 'self' data:"
        else:
            img_src = "img-src 'self' data: blob:"
        form_action = "form-action 'self'" if (p == "/member" or p.startswith("/member/")) else "form-action 'none'"
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; "
            "%s; %s; style-src 'self' 'unsafe-inline'; "
            "script-src 'self' 'unsafe-inline' https://static.cloudflareinsights.com; connect-src 'self' https://cloudflareinsights.com; worker-src 'none'; "
            "manifest-src 'self'; media-src 'none'" % (form_action, img_src),
        )

    def end_headers(self):
        self._send_security_headers()
        if getattr(self, "_proxy_response", False):
            super().end_headers()
            return
        p = self._raw_url_path()
        not_found = getattr(self, "_not_found_response", False)
        override = getattr(self, "_override_cache_control", None)
        if override is not None:
            self.send_header("Cache-Control", override)
            if _is_sensitive_path(p) or getattr(self, "_force_no_store_response", False) or not_found:
                self.send_header("X-Robots-Tag", "noindex, nofollow")
        elif _is_sensitive_path(p) or getattr(self, "_force_no_store_response", False):
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Robots-Tag", "noindex, nofollow")
        elif not_found:
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Robots-Tag", "noindex, nofollow")
        else:
            versioned = request_has_asset_version(self._raw_request_target())
            self.send_header("Cache-Control", public_cache_control(p, versioned=versioned))
            if is_image_path(p):
                cdn = "no-store" if not versioned else "max-age=0, must-revalidate"
                self.send_header("CDN-Cache-Control", cdn)
                self.send_header("Cloudflare-CDN-Cache-Control", cdn)
        super().end_headers()

    def _resolve(self):
        raw_path = self._raw_url_path()
        if _is_api_path(raw_path):
            return None, None
        p = posixpath.normpath(unquote(raw_path))
        if ".." in p.split("/"):
            return None, None
        if p == "/404.html":
            return None, None
        full = os.path.join(ROOT, p.lstrip("/"))
        if os.path.isdir(full):
            if not self.path.split("?")[0].endswith("/"):
                return "redirect", _safe_dir_redirect_location(p)
            full = os.path.join(full, "index.html")
        return ("file", full) if os.path.isfile(full) else (None, None)

    def send_head(self):
        kind, val = self._resolve()
        if kind == "redirect":
            self.send_response(301)
            self.send_header("Location", val)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        if kind is None:
            body = b"Not Found"
            nf = os.path.join(ROOT, "404.html")
            if os.path.isfile(nf):
                with open(nf, "rb") as f:
                    body = f.read()
            body = prepare_not_found_body(body)
            self._not_found_response = True
            self._override_cache_control = "no-store"
            return self._send_static_bytes(
                body,
                "text/html; charset=utf-8",
                status=404,
                etag=None,
                compressible=True,
            )
        return self._send_static_file(val)

    def _send_static_file(self, path):
        try:
            st = os.stat(path)
            with open(path, "rb") as fh:
                raw = fh.read()
        except OSError:
            self.send_error(404)
            return None
        ctype = self.guess_type(path)
        etag = weak_etag(st)
        return self._send_static_bytes(
            raw,
            ctype,
            status=200,
            etag=etag,
            compressible=is_compressible_type(ctype),
            last_modified=st.st_mtime,
        )

    def _send_not_modified(self, etag, last_modified, compressible):
        self.send_response(304)
        if etag:
            self.send_header("ETag", etag)
        if last_modified is not None:
            self.send_header("Last-Modified", self.date_time_string(last_modified))
        self.send_header("Vary", "Accept-Encoding")
        self.end_headers()
        return None

    def _send_static_bytes(self, raw, ctype, status=200, etag=None, compressible=False, last_modified=None):
        headers = self.headers if hasattr(self.headers, "get") else None
        has_range = self.command == "GET" and bool(
            self.headers.get("Range") if hasattr(self.headers, "get") else None
        )
        if hasattr(self.headers, "get_all"):
            accept_encoding = ", ".join(self.headers.get_all("Accept-Encoding") or [])
        else:
            accept_encoding = self.headers.get("Accept-Encoding") if hasattr(self.headers, "get") else None
        will_gzip = (
            compressible
            and status == 200
            and len(raw) >= GZIP_MIN_BYTES
            and not has_range
            and accepts_gzip(accept_encoding)
        )
        # Identity would be sent whenever gzip is not used; reject it before 304.
        if (not will_gzip) and identity_forbidden(accept_encoding):
            return self._send_not_acceptable()
        if headers is not None and hasattr(headers, "get_all"):
            inm = ", ".join(headers.get_all("If-None-Match") or [])
        else:
            inm = headers.get("If-None-Match") if headers is not None else None
        if etag and status == 200 and if_none_match_hits(inm, etag):
            return self._send_not_modified(etag, last_modified, compressible)
        has_inm = False
        if headers is not None:
            has_inm = "If-None-Match" in headers
        if (
            status == 200
            and last_modified is not None
            and not has_inm
            and if_modified_since_hits(
                headers.get("If-Modified-Since") if headers is not None else None,
                last_modified,
            )
        ):
            return self._send_not_modified(etag, last_modified, compressible)
        body = raw
        encoding = None
        if will_gzip:
            body = gzip.compress(raw)
            encoding = "gzip"
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if last_modified is not None:
            self.send_header("Last-Modified", self.date_time_string(last_modified))
        if etag:
            self.send_header("ETag", etag)
        self.send_header("Vary", "Accept-Encoding")
        if encoding:
            self.send_header("Content-Encoding", encoding)
        self.end_headers()
        if self.command == "HEAD":
            return None
        return io.BytesIO(body)

    def _send_not_acceptable(self):
        body = b"Not Acceptable"
        self._override_cache_control = "no-store"
        self.send_response(406)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Vary", "Accept-Encoding")
        try:
            self.end_headers()
        finally:
            self._override_cache_control = None
        if self.command == "HEAD":
            return None
        return io.BytesIO(body)

    def guess_type(self, path):
        if path.lower().endswith(".webmanifest"):
            return "application/manifest+json; charset=utf-8"
        t = super().guess_type(path)
        if t in ("text/html", "text/css", "text/plain", "application/xml", "text/xml", "application/javascript", "application/manifest+json"):
            return t + "; charset=utf-8"
        return t

    def do_GET(self):
        if self._dispatch_proxy_or_api():
            return
        super().do_GET()

    def do_HEAD(self):
        if self._dispatch_proxy_or_api():
            return
        super().do_HEAD()

    def do_POST(self):
        if self._dispatch_proxy_or_api():
            return
        self.send_error(405)

    def do_PUT(self):
        if self._dispatch_proxy_or_api():
            return
        self.send_error(501, "Unsupported method (%r)" % self.command)

    def do_PATCH(self):
        if self._dispatch_proxy_or_api():
            return
        self.send_error(501, "Unsupported method (%r)" % self.command)

    def do_DELETE(self):
        if self._dispatch_proxy_or_api():
            return
        self.send_error(501, "Unsupported method (%r)" % self.command)

    def do_OPTIONS(self):
        if self._dispatch_proxy_or_api():
            return
        self.send_error(501, "Unsupported method (%r)" % self.command)

    def _raw_request_target(self):
        line = getattr(self, "requestline", "") or ""
        words = line.split()
        if len(words) >= 2:
            return words[1]
        return self.path or ""

    def _raw_url_path(self):
        try:
            return urlsplit(self.path or "").path or ""
        except ValueError:
            return ""

    def _raw_events_path(self):
        """Original request-target path, query stripped, no normalization."""
        raw = self._raw_request_target() or ""
        return raw.split("?", 1)[0]

    def send_error(self, code, message=None, explain=None):
        try:
            code_int = int(code)
        except (TypeError, ValueError):
            code_int = None
        if code_int == 501 and self._raw_events_path() == "/api/events":
            self._handle_events()
            return
        super().send_error(code, message, explain)

    def _dispatch_proxy_or_api(self):
        """Route allowlisted proxy paths and lock /api* before static handling."""
        raw_path = self._raw_url_path()
        if _is_proxy_path(raw_path):
            if self._maybe_proxy():
                return True
            self._send_proxy_error(400, "Bad Request")
            return True
        if self._raw_events_path() == "/api/events":
            self._handle_events()
            return True
        if _is_api_path(raw_path):
            self._send_local_api_404()
            return True
        return self._maybe_proxy()

    def _send_events_status(self, code, message=None, extra_headers=None):
        body = b"" if code == 204 else ((message or "").encode("utf-8"))
        self.close_connection = True
        self.send_response(code)
        if extra_headers:
            for key, val in extra_headers:
                self.send_header(key, val)
        if code != 204:
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
        # Cache-Control / X-Robots-Tag 由 end_headers 對 /api* 統一加上，避免重複。
        self.end_headers()
        if self.command != "HEAD" and body:
            self.wfile.write(body)

    def _handle_events(self):
        if self.command != "POST":
            self._send_events_status(405, "Method Not Allowed", extra_headers=(("Allow", "POST"),))
            return
        te_headers = self.headers.get_all("Transfer-Encoding")
        if te_headers:
            self._send_events_status(400, "Bad Request")
            return
        cl_headers = self.headers.get_all("Content-Length")
        if not cl_headers:
            self._send_events_status(411, "Length Required")
            return
        if len(cl_headers) > 1:
            self._send_events_status(400, "Bad Request")
            return
        raw_len = cl_headers[0]
        raw_len = "" if raw_len is None else str(raw_len).strip()
        if "," in raw_len or not raw_len or not raw_len.isascii() or not raw_len.isdigit():
            self._send_events_status(400, "Bad Request")
            return
        if len(raw_len) > 20:
            self._send_events_status(413, "Payload Too Large")
            return
        content_length = int(raw_len)
        if content_length > events_ingest.MAX_BODY_BYTES:
            self._send_events_status(413, "Payload Too Large")
            return
        if not events_ingest.content_type_allowed(self.headers.get("Content-Type")):
            self._send_events_status(415, "Unsupported Media Type")
            return
        body = b""
        if content_length:
            sock = self.connection
            prev_timeout = None
            timed_out = False
            disconnected = False
            try:
                if sock is not None:
                    prev_timeout = sock.gettimeout()
                    sock.settimeout(events_ingest.BODY_READ_TIMEOUT)
                body = self.rfile.read(content_length)
            except (socket.timeout, TimeoutError):
                timed_out = True
            except (ConnectionResetError, BrokenPipeError, OSError):
                disconnected = True
            finally:
                if sock is not None:
                    try:
                        sock.settimeout(prev_timeout)
                    except OSError:
                        pass
            if disconnected:
                self.close_connection = True
                return
            if timed_out:
                self._send_events_status(408, "Request Timeout")
                return
            if body is None or len(body) != content_length:
                self._send_events_status(400, "Bad Request")
                return
        try:
            parsed = events_ingest.parse_event_body(body)
        except Exception:
            self._send_events_status(400, "Bad Request")
            return
        if parsed is None:
            self._send_events_status(400, "Bad Request")
            return
        try:
            peer = ""
            if self.client_address:
                peer = self.client_address[0]
            traffic, is_internal, reason, traffic_type = events_ingest.classify_traffic_details(
                headers=self.headers,
                peer=peer,
                client_internal=parsed.get("internal") is True,
                client_qa=parsed.get("qa") is True,
            )
            record = events_ingest.build_log_record(
                parsed, traffic, is_internal, reason, traffic_type
            )
            try:
                wrote = events_ingest.append_event(record)
                if not wrote:
                    reason = None
                    getter = getattr(events_ingest, "last_drop_reason", None)
                    if callable(getter):
                        reason = getter()
                    if reason == "rate_limited":
                        self._send_events_status(
                            429,
                            "Too Many Requests",
                            extra_headers=(("Retry-After", "60"),),
                        )
                        return
            except Exception:
                pass
            self._send_events_status(204)
        except Exception:
            self._send_events_status(400, "Bad Request")

    def _send_local_api_404(self):
        body = b"Not Found"
        self.close_connection = True
        self.send_response(404)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _maybe_proxy(self):
        raw = self._raw_request_target()
        candidate = _looks_like_proxy_candidate(raw) or _looks_like_proxy_candidate(self.path or "")
        parsed = None
        if candidate:
            parsed = _validate_proxy_request_path(raw)
            if parsed is None:
                self._send_proxy_error(400, "Bad Request")
                return True
        else:
            try:
                parsed = urlsplit(raw)
            except ValueError:
                return False
        path = parsed.path or ""
        if not _is_proxy_path(path):
            return False
        if parsed is None or _validate_proxy_request_path(raw) is None:
            self._send_proxy_error(400, "Bad Request")
            return True
        if self.command in ("GET", "HEAD") and _is_member_account_path(path):
            authed = member_session_authenticated(self.headers)
            if authed is False:
                self._send_guest_account_redirect()
                return True
        self._proxy_to_auth(parsed)
        return True

    def _send_guest_account_redirect(self):
        location = "/member/login?next=" + quote("/member/account", safe="")
        self.send_response(302)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _read_proxy_body(self):
        te_headers = self.headers.get_all("Transfer-Encoding")
        cl_headers = self.headers.get_all("Content-Length")
        if te_headers:
            if cl_headers:
                self._send_proxy_error(400, "Bad Request")
                return None
            self._send_proxy_error(411, "Length Required")
            return None
        if not cl_headers:
            return b""
        if len(cl_headers) > 1:
            self._send_proxy_error(400, "Bad Request")
            return None
        raw = cl_headers[0]
        raw = "" if raw is None else str(raw).strip()
        if not raw or not raw.isascii() or not raw.isdigit():
            self._send_proxy_error(400, "Bad Request")
            return None
        if len(raw) > 20:
            self._send_proxy_error(413, "Payload Too Large")
            return None
        content_length = int(raw)
        if content_length > MAX_PROXY_BODY:
            self._send_proxy_error(413, "Payload Too Large")
            return None
        if content_length == 0:
            return b""
        sock = self.connection
        prev_timeout = None
        timed_out = False
        body = None
        try:
            if sock is not None:
                prev_timeout = sock.gettimeout()
                sock.settimeout(PROXY_BODY_READ_TIMEOUT)
            body = self.rfile.read(content_length)
        except (socket.timeout, TimeoutError):
            timed_out = True
        finally:
            if sock is not None:
                try:
                    sock.settimeout(prev_timeout)
                except OSError:
                    pass
        if timed_out:
            self.close_connection = True
            self._send_proxy_error(408, "Request Timeout")
            return None
        if body is None or len(body) != content_length:
            self.close_connection = True
            self._send_proxy_error(400, "Bad Request")
            return None
        return body

    def _proxy_to_auth(self, parsed):
        body = self._read_proxy_body()
        if body is None:
            return
        cache_key = None
        if not body:
            cache_key = member_static_cache_key(
                self.command, self._raw_request_target(), parsed, self.headers
            )
        if cache_key is not None:
            cached = MEMBER_STATIC_CACHE.get(cache_key, time.monotonic())
            if cached is not None:
                self._send_member_static_cached(cached)
                return
        upstream_path = parsed.path or "/"
        if parsed.query:
            upstream_path += "?" + parsed.query
        headers = {
            "Host": AUTH_HOST,
            "X-TMF-Site": SITE_CODE,
            "X-Forwarded-Host": FORWARDED_HOST,
            "X-Forwarded-Proto": "https",
            "Accept-Encoding": "identity",
        }
        request_hop_by_hop = _connection_header_tokens(self.headers)
        for name in PROXY_REQ_HEADERS:
            if name.lower() in request_hop_by_hop:
                continue
            val = self.headers.get(name)
            if val:
                headers[name] = val
        if body:
            headers["Content-Length"] = str(len(body))
        conn = None
        try:
            conn = http.client.HTTPSConnection(AUTH_HOST, AUTH_PORT, timeout=AUTH_TIMEOUT)
            upstream_method = "GET" if self.command == "HEAD" else self.command
            conn.request(upstream_method, upstream_path, body=body if body else None, headers=headers)
            resp = conn.getresponse()
            declared = None
            if hasattr(resp, "getheader"):
                declared = resp.getheader("Content-Length")
            elif getattr(resp, "headers", None) is not None:
                declared = resp.headers.get("Content-Length")
            declared_length = None
            if declared is not None:
                token = str(declared).strip()
                if token.isdigit():
                    declared_length = int(token)
                    if declared_length > MAX_PROXY_RESPONSE_BODY:
                        self._send_proxy_error(502, "Bad Gateway")
                        return
            chunks = []
            total = 0
            while total <= MAX_PROXY_RESPONSE_BODY:
                remaining = (MAX_PROXY_RESPONSE_BODY + 1) - total
                chunk = resp.read(min(65536, remaining))
                if chunk is None:
                    chunk = b""
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
            if total > MAX_PROXY_RESPONSE_BODY:
                self._send_proxy_error(502, "Bad Gateway")
                return
            resp_body = b"".join(chunks)
            status = getattr(resp, "status", None)
            has_body = not (
                status in (204, 304)
                or (isinstance(status, int) and 100 <= status < 200)
            )
            if has_body and declared_length is not None and len(resp_body) < declared_length:
                self._send_proxy_error(502, "Bad Gateway")
                return
            remaining_unread = getattr(resp, "length", None)
            if isinstance(remaining_unread, int) and remaining_unread > 0:
                self._send_proxy_error(502, "Bad Gateway")
                return
            path_only = parsed.path or "/"
            if cache_key is not None and member_static_response_cacheable(
                path_only, status, resp.headers, resp_body, self.command
            ):
                rewritten = rewrite_proxied_member_body(path_only, resp.headers, resp_body)
                entry = self._store_member_static(cache_key, resp, rewritten)
                self._send_member_static_cached(entry)
                return
            self._send_proxy_response(path_only, resp, resp_body)
        except (socket.timeout, TimeoutError):
            self._send_proxy_error(504, "Gateway Timeout")
        except (OSError, http.client.HTTPException):
            self._send_proxy_error(502, "Bad Gateway")
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    def _connection_tokens(self, resp):
        headers = getattr(resp, "headers", None)
        if headers is not None:
            return _connection_header_tokens(headers)
        tokens = set()
        raw = resp.getheader("Connection") or ""
        for part in raw.split(","):
            name = part.strip().lower()
            if name:
                tokens.add(name)
        return tokens

    def _send_proxy_response(self, path, resp, body):
        skip = set(HOP_BY_HOP)
        response_hop_by_hop = self._connection_tokens(resp)
        skip.update(response_hop_by_hop)
        skip.update(_SITE_SECURITY_HEADER_NAMES)
        original = body
        body = rewrite_proxied_member_body(path, getattr(resp, "headers", None), body)
        cookies = resp.headers.get_all("Set-Cookie") if hasattr(resp.headers, "get_all") else None
        force_no_store = _force_no_store(path) or bool(cookies)
        if force_no_store:
            skip.add("cache-control")
            skip.add("x-robots-tag")
        self._proxy_response = True
        try:
            self.send_response(resp.status)
            seen = set()
            for key, val in resp.getheaders():
                lk = key.lower()
                if lk in skip:
                    continue
                if lk in seen and lk not in ("vary", "content-security-policy"):
                    continue
                if lk == "set-cookie":
                    continue
                self.send_header(key, val)
                seen.add(lk)
            if cookies and "set-cookie" not in response_hop_by_hop:
                for cookie in cookies:
                    self.send_header("Set-Cookie", cookie)
            if force_no_store:
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Robots-Tag", "noindex, nofollow")
            rewritten = body != original
            if self.command == "HEAD" and not rewritten:
                preserved = _preserved_content_length(getattr(resp, "headers", None))
                self.send_header(
                    "Content-Length",
                    preserved if preserved is not None else str(len(body)),
                )
            else:
                self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        finally:
            self._proxy_response = False

    def _store_member_static(self, cache_key, resp, body):
        headers = _stored_member_static_headers(resp.headers)
        etag = _strong_etag(body)
        headers = [(k, v) for k, v in headers if k.lower() != "etag"]
        headers.append(("ETag", etag))
        entry = {
            "status": 200,
            "headers": headers,
            "body": bytes(body),
            "etag": etag,
        }
        MEMBER_STATIC_CACHE.put(
            cache_key,
            entry,
            time.monotonic(),
            MEMBER_STATIC_CACHE_TTL,
            MEMBER_STATIC_CACHE_MAX_ENTRIES,
        )
        stored = dict(entry)
        return stored

    def _send_member_static_cached(self, entry):
        body = entry["body"]
        etag = entry.get("etag")
        inm = self.headers.get("If-None-Match") if self.headers is not None else None
        not_modified = bool(etag) and if_none_match_hits(inm, etag)
        self._proxy_response = True
        try:
            self.send_response(304 if not_modified else 200)
            for key, val in entry["headers"]:
                lk = key.lower()
                if lk in _SITE_SECURITY_HEADER_NAMES:
                    continue
                if not_modified and lk in ("content-type",):
                    continue
                self.send_header(key, val)
            self.send_header("Cache-Control", "public, max-age=%d" % MEMBER_STATIC_CACHE_TTL)
            self.send_header("X-Robots-Tag", "noindex, nofollow")
            if not not_modified:
                self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if not not_modified and self.command != "HEAD":
                self.wfile.write(body)
        finally:
            self._proxy_response = False

    def _send_proxy_error(self, code, message):
        body = message.encode("utf-8")
        self._proxy_response = True
        self.close_connection = True
        try:
            self.send_response(code)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Robots-Tag", "noindex, nofollow")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        finally:
            self._proxy_response = False


class QuietThreadingHTTPServer(ThreadingHTTPServer):
    """Drop default stderr traceback and client address on handler errors."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._error_lock = threading.Lock()
        self.error_count = 0
        self.recent_errors = collections.deque(maxlen=100)

    def handle_error(self, request, client_address):
        exc_type = sys.exc_info()[0]
        type_name = exc_type.__name__ if exc_type is not None else "Exception"
        record = {
            "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "type": type_name,
        }
        with self._error_lock:
            self.error_count += 1
            self.recent_errors.append(record)

    def get_error_stats(self):
        with self._error_lock:
            return {
                "count": self.error_count,
                "recent": [dict(item) for item in self.recent_errors],
            }


if __name__ == "__main__":
    QuietThreadingHTTPServer.daemon_threads = True
    httpd = QuietThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    httpd.serve_forever()
