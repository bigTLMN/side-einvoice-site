#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只服務 public/ 的極簡靜態伺服器（不列目錄、乾淨網址、404 頁）。
用法：python serve.py [port]，預設 127.0.0.1:8796

會員／帳務路徑以同源反向代理轉到 https://auth.tmfdesk.com，
靜態頁的方法、標頭與 CSP 維持不變。
"""
import http.client
import os
import posixpath
import socket
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "public")
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8796

AUTH_HOST = "auth.tmfdesk.com"
AUTH_PORT = 443
AUTH_TIMEOUT = 15
MAX_PROXY_BODY = 1_048_576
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


def _force_no_store(path):
    return path == "/member" or path.startswith("/member/") or path.startswith("/api/")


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


class Handler(SimpleHTTPRequestHandler):
    server_version = "site"
    sys_version = ""

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def log_message(self, fmt, *args):
        pass

    def end_headers(self):
        if getattr(self, "_proxy_response", False):
            super().end_headers()
            return
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Strict-Transport-Security", "max-age=31536000")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        p = urlsplit(self.path).path
        # 與工具頁 meta CSP 對齊（HTTP 另含 frame-ancestors）；全站送出
        if p.startswith("/tools"):
            img_src = "img-src 'self' data:"
        else:
            img_src = "img-src 'self' data: blob:"
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; "
            "form-action 'none'; %s; style-src 'self' 'unsafe-inline'; "
            "script-src 'self' 'unsafe-inline' https://static.cloudflareinsights.com; connect-src 'self' https://cloudflareinsights.com; worker-src 'none'; "
            "manifest-src 'self'; media-src 'none'" % img_src,
        )
        if p.startswith("/assets/"):
            self.send_header("Cache-Control", "public, max-age=86400")
        else:
            self.send_header("Cache-Control", "public, max-age=300")
        super().end_headers()

    def _resolve(self):
        p = posixpath.normpath(unquote(urlsplit(self.path).path))
        if ".." in p.split("/"):
            return None, None
        full = os.path.join(ROOT, p.lstrip("/"))
        if os.path.isdir(full):
            if not self.path.split("?")[0].endswith("/"):
                return "redirect", p.rstrip("/") + "/"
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
            self.send_response(404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
            return None
        return super().send_head()

    def guess_type(self, path):
        if path.lower().endswith(".webmanifest"):
            return "application/manifest+json; charset=utf-8"
        t = super().guess_type(path)
        if t in ("text/html", "text/css", "text/plain", "application/xml", "text/xml", "application/javascript", "application/manifest+json"):
            return t + "; charset=utf-8"
        return t

    def do_GET(self):
        if self._maybe_proxy():
            return
        super().do_GET()

    def do_HEAD(self):
        if self._maybe_proxy():
            return
        super().do_HEAD()

    def do_POST(self):
        if self._maybe_proxy():
            return
        self.send_error(405)

    def do_PUT(self):
        if self._maybe_proxy():
            return
        self.send_error(501, "Unsupported method (%r)" % self.command)

    def do_PATCH(self):
        if self._maybe_proxy():
            return
        self.send_error(501, "Unsupported method (%r)" % self.command)

    def do_DELETE(self):
        if self._maybe_proxy():
            return
        self.send_error(501, "Unsupported method (%r)" % self.command)

    def do_OPTIONS(self):
        if self._maybe_proxy():
            return
        self.send_error(501, "Unsupported method (%r)" % self.command)

    def _raw_request_target(self):
        line = getattr(self, "requestline", "") or ""
        words = line.split()
        if len(words) >= 2:
            return words[1]
        return self.path or ""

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
        self._proxy_to_auth(parsed)
        return True

    def _read_proxy_body(self):
        te = self.headers.get("Transfer-Encoding")
        cl_raw = self.headers.get("Content-Length")
        if te and "chunked" in te.lower():
            self._send_proxy_error(411, "Length Required")
            return None
        if cl_raw is None or cl_raw == "":
            return b""
        cl_raw = cl_raw.strip()
        if not cl_raw.isdigit():
            self._send_proxy_error(400, "Bad Request")
            return None
        length = int(cl_raw)
        if length > MAX_PROXY_BODY:
            self._send_proxy_error(413, "Payload Too Large")
            return None
        if length == 0:
            return b""
        body = self.rfile.read(length)
        if body is None or len(body) != length:
            self._send_proxy_error(400, "Bad Request")
            return None
        return body

    def _proxy_to_auth(self, parsed):
        body = self._read_proxy_body()
        if body is None:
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
        for name in PROXY_REQ_HEADERS:
            val = self.headers.get(name)
            if val:
                headers[name] = val
        if body:
            headers["Content-Length"] = str(len(body))
        conn = None
        try:
            conn = http.client.HTTPSConnection(AUTH_HOST, AUTH_PORT, timeout=AUTH_TIMEOUT)
            conn.request(self.command, upstream_path, body=body if body else None, headers=headers)
            resp = conn.getresponse()
            resp_body = resp.read()
            self._send_proxy_response(parsed.path or "/", resp, resp_body)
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
        tokens = set()
        raw = resp.getheader("Connection") or ""
        for part in raw.split(","):
            name = part.strip().lower()
            if name:
                tokens.add(name)
        return tokens

    def _send_proxy_response(self, path, resp, body):
        skip = set(HOP_BY_HOP)
        skip.update(self._connection_tokens(resp))
        force_no_store = _force_no_store(path)
        if force_no_store:
            skip.add("cache-control")
        self._proxy_response = True
        try:
            self.send_response(resp.status)
            seen = set()
            for key, val in resp.getheaders():
                lk = key.lower()
                if lk in skip or lk in seen and lk != "vary":
                    continue
                if lk == "set-cookie":
                    continue
                self.send_header(key, val)
                seen.add(lk)
            cookies = resp.headers.get_all("Set-Cookie") if hasattr(resp.headers, "get_all") else None
            if cookies:
                for cookie in cookies:
                    self.send_header("Set-Cookie", cookie)
            if force_no_store:
                self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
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
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        finally:
            self._proxy_response = False


if __name__ == "__main__":
    ThreadingHTTPServer.daemon_threads = True
    httpd = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    httpd.serve_forever()
