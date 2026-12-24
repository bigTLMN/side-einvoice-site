#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只服務 public/ 的極簡靜態伺服器（不列目錄、乾淨網址、404 頁）。
用法：python serve.py [port]，預設 127.0.0.1:8796
"""
import os
import posixpath
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "public")
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8796


class Handler(SimpleHTTPRequestHandler):
    server_version = "site"
    sys_version = ""

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def log_message(self, fmt, *args):
        pass

    def end_headers(self):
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

    def do_POST(self):
        self.send_error(405)


if __name__ == "__main__":
    ThreadingHTTPServer.daemon_threads = True
    httpd = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    httpd.serve_forever()
