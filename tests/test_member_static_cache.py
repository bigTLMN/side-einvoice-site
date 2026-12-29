#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""/_member/ 靜態資源站內快取，以及登入態／動態路徑的安全繞過。"""
from __future__ import annotations

import http.client
import os
import socket
import sys
import threading
import time
import unittest
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import serve  # noqa: E402


def _free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


JS_BODY = b"console.log('member');\n" * 40
CSS_BODY = b".tmf-member{display:block}\n" * 20


class _UpstreamState:
    def __init__(self):
        self.lock = threading.Lock()
        self.hits = []
        self.routes = {}

    def record(self, method, path):
        with self.lock:
            self.hits.append((method, path))

    def count(self, path_prefix=None):
        with self.lock:
            if path_prefix is None:
                return len(self.hits)
            return sum(1 for _, p in self.hits if p.split("?", 1)[0] == path_prefix)


class _MockUpstream(BaseHTTPRequestHandler):
    state = None

    def log_message(self, fmt, *args):
        pass

    def _handle(self):
        state = self.state
        state.record(self.command, self.path)
        path = self.path.split("?", 1)[0]
        route = state.routes.get(path)
        if route is None:
            if path == "/_member/member.js":
                route = (200, [("Content-Type", "application/javascript; charset=utf-8"), ("Cache-Control", "public, max-age=300")], JS_BODY)
            elif path == "/_member/member.css":
                route = (200, [("Content-Type", "text/css; charset=utf-8"), ("Cache-Control", "public, max-age=300")], CSS_BODY)
            else:
                route = (200, [("Content-Type", "application/json"), ("Cache-Control", "no-store")], b'{"ok":true}')
        status, headers, body = route
        self.send_response(status)
        for key, val in headers:
            self.send_header(key, val)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    do_GET = _handle
    do_HEAD = _handle
    do_POST = _handle


class MemberStaticCacheTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.state = _UpstreamState()
        handler = type("MockUpstream", (_MockUpstream,), {"state": cls.state})
        cls.upstream_port = _free_port()
        cls.upstream = ThreadingHTTPServer(("127.0.0.1", cls.upstream_port), handler)
        cls.upstream.daemon_threads = True
        cls.up_thread = threading.Thread(target=cls.upstream.serve_forever, daemon=True)
        cls.up_thread.start()

        cls.port = _free_port()
        cls.httpd = serve.QuietThreadingHTTPServer(("127.0.0.1", cls.port), serve.Handler)
        cls.httpd.daemon_threads = True
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        for server in (cls.httpd, cls.upstream):
            server.shutdown()
            server.server_close()
        cls.thread.join(timeout=5)
        cls.up_thread.join(timeout=5)

    def setUp(self):
        serve.MEMBER_STATIC_CACHE.clear()
        with self.state.lock:
            self.state.hits.clear()
            self.state.routes.clear()
        port = self.upstream_port

        class LocalUpstreamConnection(http.client.HTTPConnection):
            def __init__(self, host, port_=None, timeout=None, **kwargs):
                super().__init__("127.0.0.1", port, timeout=timeout)

        self._patch = patch.object(serve.http.client, "HTTPSConnection", LocalUpstreamConnection)
        self._patch.start()

    def tearDown(self):
        self._patch.stop()
        serve.MEMBER_STATIC_CACHE.clear()

    def request(self, method, path, headers=None, body=None):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(method, path, body=body, headers=headers or {})
        resp = conn.getresponse()
        data = resp.read()
        result = {
            "status": resp.status,
            "body": data,
            "raw_headers": list(resp.getheaders()),
        }
        conn.close()
        return result

    @staticmethod
    def hv(resp, name):
        return [v for k, v in resp["raw_headers"] if k.lower() == name.lower()]

    def test_static_assets_cached_then_refresh_after_ttl(self):
        for path, body in (("/_member/member.js?v=1", JS_BODY), ("/_member/member.css?v=1", CSS_BODY)):
            serve.MEMBER_STATIC_CACHE.clear()
            base = path.split("?", 1)[0]
            before = self.state.count(base)
            first = self.request("GET", path)
            self.assertEqual(first["status"], 200, path)
            self.assertEqual(first["body"], body)
            self.assertEqual(self.hv(first, "Cache-Control"), ["public, max-age=%d" % serve.MEMBER_STATIC_CACHE_TTL])
            self.assertTrue(self.hv(first, "Content-Type")[0].startswith("application/javascript" if path.endswith("js?v=1") else "text/css"))
            self.assertTrue(self.hv(first, "ETag"))
            self.assertEqual(self.hv(first, "Set-Cookie"), [])
            second = self.request("GET", path)
            self.assertEqual(second["status"], 200)
            self.assertEqual(second["body"], body)
            self.assertEqual(self.hv(second, "Cache-Control"), self.hv(first, "Cache-Control"))
            self.assertEqual(self.hv(second, "ETag"), self.hv(first, "ETag"))
            self.assertEqual(self.state.count(base) - before, 1, path)

        with patch.object(serve, "MEMBER_STATIC_CACHE_TTL", 1):
            serve.MEMBER_STATIC_CACHE.clear()
            before = self.state.count("/_member/member.js")
            self.request("GET", "/_member/member.js?v=1")
            self.request("GET", "/_member/member.js?v=1")
            self.assertEqual(self.state.count("/_member/member.js") - before, 1)
            time.sleep(1.1)
            again = self.request("GET", "/_member/member.js?v=1")
            self.assertEqual(again["status"], 200)
            self.assertEqual(again["body"], JS_BODY)
            self.assertEqual(self.state.count("/_member/member.js") - before, 2)

    def test_query_string_is_part_of_cache_key(self):
        self.request("GET", "/_member/member.js?v=1")
        self.request("GET", "/_member/member.js?v=2")
        self.request("GET", "/_member/member.js?v=2")
        self.assertEqual(self.state.count("/_member/member.js"), 2)

    def test_if_none_match_returns_304_from_cache(self):
        first = self.request("GET", "/_member/member.css?v=1")
        etag = self.hv(first, "ETag")[0]
        inm = self.request("GET", "/_member/member.css?v=1", headers={"If-None-Match": etag})
        self.assertEqual(inm["status"], 304)
        self.assertEqual(inm["body"], b"")
        self.assertEqual(self.hv(inm, "ETag"), [etag])
        self.assertEqual(self.state.count("/_member/member.css"), 1)

    def test_head_does_not_poison_get_cache(self):
        head = self.request("HEAD", "/_member/member.js?v=1")
        self.assertEqual(head["status"], 200)
        self.assertEqual(head["body"], b"")
        self.assertEqual(self.hv(head, "Content-Length"), [str(len(JS_BODY))])
        got = self.request("GET", "/_member/member.js?v=1")
        self.assertEqual(got["status"], 200)
        self.assertEqual(got["body"], JS_BODY)
        head2 = self.request("HEAD", "/_member/member.js?v=1")
        self.assertEqual(head2["body"], b"")
        self.assertEqual(self.hv(head2, "Content-Length"), [str(len(JS_BODY))])
        # HEAD 由代理改以 GET 向上游取完整內容，因此可安全寫入；之後 GET 命中快取。
        self.assertEqual(self.state.count("/_member/member.js"), 1)

    def test_head_with_empty_upstream_body_is_not_stored(self):
        self.assertFalse(
            serve.member_static_response_cacheable(
                "/_member/member.js",
                200,
                _Headers([("Content-Type", "application/javascript")]),
                b"",
                "HEAD",
            )
        )

    def test_login_html_strips_demo_credentials(self):
        html = (
            "<!DOCTYPE html><html><body>"
            "<h1>登入會員</h1>"
            "<p class=\"tmf-m-hint\" role=\"status\">測試期間可使用 admin / admin 登入。</p>"
            "<form data-tmf-form=\"login\"></form>"
            "</body></html>"
        ).encode("utf-8")
        with self.state.lock:
            self.state.routes["/member/login"] = (
                200,
                [("Content-Type", "text/html; charset=utf-8"), ("Cache-Control", "no-store")],
                html,
            )
        resp = self.request("GET", "/member/login?next=%2Farticles%2F")
        self.assertEqual(resp["status"], 200)
        self.assertNotIn("admin / admin".encode("utf-8"), resp["body"])
        self.assertNotIn("測試期間可使用".encode("utf-8"), resp["body"])
        self.assertIn("登入會員".encode("utf-8"), resp["body"])
        self.assertEqual(self.hv(resp, "Cache-Control"), ["no-store"])
        self.assertEqual(self.hv(resp, "Content-Length"), [str(len(resp["body"]))])

    def test_auth_and_dynamic_paths_always_bypass(self):
        paths = (
            "/_member/api/session",
            "/_member/me",
            "/_member/session",
            "/_member/login",
            "/_member/logout",
            "/api/auth/me",
            "/api/member/profile",
            "/member/login",
            "/_member/other.js",
        )
        for path in paths:
            for _ in range(2):
                resp = self.request("GET", path)
                self.assertEqual(resp["status"], 200, path)
                self.assertEqual(self.hv(resp, "Cache-Control"), ["no-store"], path)
            self.assertEqual(self.state.count(path), 2, path)
        self.assertEqual(len(serve.MEMBER_STATIC_CACHE), 0)

    def test_post_bypasses_cache(self):
        self.request("GET", "/_member/member.js?v=1")
        for _ in range(2):
            resp = self.request("POST", "/_member/member.js?v=1", body=b"x", headers={"Content-Type": "text/plain"})
            self.assertEqual(self.hv(resp, "Cache-Control"), ["no-store"])
        self.assertEqual(self.state.count("/_member/member.js"), 3)

    def test_path_traversal_never_cached(self):
        for path in (
            "/_member/../_member/member.js",
            "/_member/%2e%2e/_member/member.js",
            "/_member/%6dember.js",
            "/_member/member%2ejs",
            "/_member/./member.js",
        ):
            for _ in range(2):
                resp = self.request("GET", path)
                self.assertNotEqual(self.hv(resp, "Cache-Control"), ["public, max-age=%d" % serve.MEMBER_STATIC_CACHE_TTL], path)
        self.assertEqual(len(serve.MEMBER_STATIC_CACHE), 0)

    def test_cookie_or_authorization_always_bypass(self):
        self.request("GET", "/_member/member.js?v=1")
        self.assertEqual(self.state.count("/_member/member.js"), 1)
        for headers in ({"Cookie": "tmf_member=abc"}, {"Authorization": "Bearer abc"}):
            for _ in range(2):
                resp = self.request("GET", "/_member/member.js?v=1", headers=headers)
                self.assertEqual(resp["status"], 200)
                self.assertEqual(resp["body"], JS_BODY)
                self.assertEqual(self.hv(resp, "Cache-Control"), ["no-store"], headers)
        # 帶 Cookie／Authorization 的請求既不讀也不寫快取。
        self.assertEqual(self.state.count("/_member/member.js"), 5)
        serve.MEMBER_STATIC_CACHE.clear()
        self.request("GET", "/_member/member.css?v=1", headers={"Cookie": "a=1"})
        self.request("GET", "/_member/member.css?v=1")
        self.assertEqual(self.state.count("/_member/member.css"), 2)

    def test_uncacheable_upstream_responses_are_never_cached(self):
        cases = {
            "set-cookie": (200, [("Content-Type", "application/javascript"), ("Set-Cookie", "sid=1; Path=/")], JS_BODY),
            "private": (200, [("Content-Type", "application/javascript"), ("Cache-Control", "private, max-age=60")], JS_BODY),
            "no-store": (200, [("Content-Type", "application/javascript"), ("Cache-Control", "no-store")], JS_BODY),
            "no-cache": (200, [("Content-Type", "application/javascript"), ("Cache-Control", "no-cache")], JS_BODY),
            "vary-cookie": (200, [("Content-Type", "application/javascript"), ("Vary", "Cookie")], JS_BODY),
            "vary-star": (200, [("Content-Type", "application/javascript"), ("Vary", "*")], JS_BODY),
            "404": (404, [("Content-Type", "application/javascript")], b"missing"),
            "500": (500, [("Content-Type", "application/javascript")], b"err"),
            "html": (200, [("Content-Type", "text/html; charset=utf-8")], b"<html></html>"),
        }
        for name, route in cases.items():
            serve.MEMBER_STATIC_CACHE.clear()
            with self.state.lock:
                self.state.routes["/_member/member.js"] = route
            before = self.state.count("/_member/member.js")
            first = self.request("GET", "/_member/member.js?v=1")
            second = self.request("GET", "/_member/member.js?v=1")
            self.assertEqual(first["status"], route[0], name)
            self.assertEqual(second["status"], route[0], name)
            self.assertEqual(self.hv(first, "Cache-Control"), ["no-store"], name)
            self.assertEqual(self.state.count("/_member/member.js") - before, 2, name)
            self.assertEqual(len(serve.MEMBER_STATIC_CACHE), 0, name)
            if name == "set-cookie":
                self.assertEqual(self.hv(first, "Set-Cookie"), ["sid=1; Path=/"])

    def test_oversized_entry_not_cached(self):
        with patch.object(serve, "MEMBER_STATIC_CACHE_MAX_ENTRY_BYTES", 16):
            self.request("GET", "/_member/member.js?v=1")
            self.request("GET", "/_member/member.js?v=1")
        self.assertEqual(self.state.count("/_member/member.js"), 2)
        self.assertEqual(len(serve.MEMBER_STATIC_CACHE), 0)

    def test_cache_entry_bound(self):
        cache = serve._MemberStaticCache()
        now = time.monotonic()
        for i in range(5):
            cache.put("k%d" % i, {"body": b"x"}, now, 60, 3)
        self.assertEqual(len(cache), 3)
        self.assertIsNone(cache.get("k0", now))
        self.assertIsNotNone(cache.get("k4", now))


class _Headers:
    def __init__(self, pairs):
        self._pairs = list(pairs)

    def get_all(self, name):
        vals = [v for k, v in self._pairs if k.lower() == name.lower()]
        return vals or None

    def items(self):
        return list(self._pairs)


if __name__ == "__main__":
    unittest.main()
