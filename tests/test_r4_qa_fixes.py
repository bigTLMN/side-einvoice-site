#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第 4 輪 QA：skip 焦點、會員中心轉址、auth/me 欄位、HSTS、搜尋關閉鈕、快速換頁。"""
from __future__ import annotations

import json
import re
import socket
import sys
import threading
import time
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import serve  # noqa: E402


MEMBER_JS = r"""
  function bindLogin(form) {}
  function refreshMe() {
    return api("/api/auth/me").then(function (res) {
      if (res.ok && res.data) state.me = res.data;
      else state.me = { authenticated: false, demo_admin_enabled: true };
      renderSlot();
      return state.me;
    }).catch(function () {
      state.me = { authenticated: false, demo_admin_enabled: true };
      renderSlot();
      return state.me;
    });
  }
  function boot() {
    var page = document.body && document.body.getAttribute("data-tmf-member-page");
    refreshMe().then(function () {
      if (page === "account") loadAccount();
      if (page === "result") loadResult();
    });
  }
  function api(path, options) {
    return fetch(path, {
      method: opts.method || "GET",
      credentials: "include",
    });
  }
""".encode("utf-8")

ACCOUNT_HTML = """<!DOCTYPE html>
<html lang="zh-Hant-TW">
<head><title>會員中心</title></head>
<body data-tmf-member-page="account">
  <h1>會員中心</h1>
  <p>帳號資料</p>
  <p>Email —</p>
</body>
</html>
""".encode("utf-8")


def _free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _header_values(resp, name):
    return [v for k, v in resp["raw_headers"] if k.lower() == name.lower()]


class CssAndBuildR4Tests(unittest.TestCase):
    def test_main_focus_is_visible_after_skip_link(self):
        css = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
        self.assertNotRegex(css, r"main:focus\{outline:\s*none\}")
        self.assertRegex(css, r"#main:focus(?:-visible)?\{[^}]*outline:\s*2px solid")
        home = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="main"', home)
        self.assertIn('tabindex="-1"', home)

    def test_search_esc_button_meets_minimum_target(self):
        css = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
        rule = re.search(r"\.sd-esc\{[^}]+\}", css)
        self.assertIsNotNone(rule)
        body = rule.group(0).replace(" ", "")
        height = re.search(r"min-height:(\d+)px", body)
        width = re.search(r"min-width:(\d+)px", body)
        self.assertIsNotNone(height, body)
        self.assertGreaterEqual(int(height.group(1)), 24, body)
        if width:
            self.assertGreaterEqual(int(width.group(1)), 24, body)
        mobile = css[css.find("@media (max-width:640px)") :]
        mobile_rule = re.search(r"\.sd-esc\{[^}]+\}", mobile)
        self.assertIsNotNone(mobile_rule)
        mobile_body = mobile_rule.group(0).replace(" ", "")
        mobile_h = re.search(r"min-height:(\d+)px", mobile_body)
        self.assertIsNotNone(mobile_h, mobile_body)
        self.assertGreaterEqual(int(mobile_h.group(1)), 44, mobile_body)


class MemberRewriteR4Tests(unittest.TestCase):
    def test_auth_me_waits_until_page_stays(self):
        headers = [("Content-Type", "application/javascript; charset=utf-8")]
        out = serve.rewrite_proxied_member_body("/_member/member.js", headers, MEMBER_JS).decode("utf-8")
        self.assertIn("pagehide", out)
        self.assertTrue(
            'addEventListener("load"' in out or "readyState" in out,
            "auth/me should wait until the page is likely to stay",
        )
        self.assertNotIn("demo_admin_enabled: true", out)
        boot = out[out.find("function boot") :]
        self.assertIn("renderSlot()", boot)
        self.assertNotRegex(boot, r"refreshMe\(\)\.then")

    def test_unauthenticated_auth_me_hides_demo_flag(self):
        headers = [("Content-Type", "application/json; charset=utf-8")]
        raw = b'{"authenticated":false,"demo_admin_enabled":true}'
        out = serve.rewrite_proxied_member_body("/api/auth/me", headers, raw)
        data = json.loads(out.decode("utf-8"))
        self.assertEqual(data.get("authenticated"), False)
        self.assertNotIn("demo_admin_enabled", data)

    def test_authenticated_auth_me_keeps_session_fields(self):
        headers = [("Content-Type", "application/json; charset=utf-8")]
        raw = b'{"authenticated":true,"user":{"email":"a@example.com"},"csrf":"tok"}'
        out = serve.rewrite_proxied_member_body("/api/auth/me", headers, raw)
        data = json.loads(out.decode("utf-8"))
        self.assertTrue(data.get("authenticated"))
        self.assertEqual(data.get("csrf"), "tok")
        self.assertEqual(data["user"]["email"], "a@example.com")


class LiveServerR4Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = _free_port()
        server_cls = getattr(serve, "QuietThreadingHTTPServer", ThreadingHTTPServer)
        cls.httpd = server_cls(("127.0.0.1", cls.port), serve.Handler)
        cls.httpd.daemon_threads = True
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        deadline = time.time() + 3
        while time.time() < deadline:
            try:
                conn = HTTPConnection("127.0.0.1", cls.port, timeout=0.3)
                conn.request("GET", "/")
                conn.getresponse().read()
                conn.close()
                break
            except OSError:
                time.sleep(0.05)
        else:
            raise RuntimeError("serve.Handler did not start")

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def request(self, method, path, headers=None):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(method, path, headers=headers or {})
        resp = conn.getresponse()
        data = resp.read()
        result = {
            "status": resp.status,
            "body": data,
            "raw_headers": list(resp.getheaders()),
        }
        conn.close()
        return result

    def test_hsts_includes_subdomains(self):
        resp = self.request("GET", "/")
        values = _header_values(resp, "Strict-Transport-Security")
        self.assertEqual(len(values), 1)
        self.assertIn("max-age=31536000", values[0])
        self.assertIn("includeSubDomains", values[0])

    def test_guest_account_redirects_to_login(self):
        def fake_proxy(handler, parsed):
            handler._send_proxy_response(
                parsed.path or "/",
                type("R", (), {"status": 200, "headers": {}, "getheaders": lambda self: [("Content-Type", "text/html; charset=utf-8")]})(),
                ACCOUNT_HTML,
            )

        with patch.object(serve.Handler, "_proxy_to_auth", fake_proxy):
            resp = self.request("GET", "/member/account")
        self.assertIn(resp["status"], (302, 303, 307))
        location = "".join(_header_values(resp, "Location"))
        self.assertIn("/member/login", location)
        self.assertIn("account", location)
        html = resp["body"].decode("utf-8", "replace")
        self.assertNotIn("帳號資料", html)
        self.assertNotIn("本文由 AI 協助生成", html)

    def test_guest_auth_me_omits_demo_admin_flag(self):
        def fake_proxy(handler, parsed):
            body = b'{"authenticated":false,"demo_admin_enabled":true}'
            resp = type(
                "R",
                (),
                {
                    "status": 200,
                    "headers": type("H", (), {"get_all": lambda self, name: None, "items": lambda self: []})(),
                    "getheaders": lambda self: [
                        ("Content-Type", "application/json; charset=utf-8"),
                        ("Cache-Control", "no-store"),
                    ],
                },
            )()
            handler._send_proxy_response(parsed.path or "/", resp, body)

        with patch.object(serve.Handler, "_proxy_to_auth", fake_proxy):
            resp = self.request("GET", "/api/auth/me")
        self.assertEqual(resp["status"], 200)
        data = json.loads(resp["body"].decode("utf-8"))
        self.assertEqual(data.get("authenticated"), False)
        self.assertNotIn("demo_admin_enabled", data)


if __name__ == "__main__":
    unittest.main()
