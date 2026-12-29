#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第 2 輪 QA：會員安全標頭、觸控尺寸、登入空白檢查、會員頁導覽、404 與麵包屑。"""
from __future__ import annotations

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


LOGIN_HTML = """<!DOCTYPE html>
<html lang="zh-Hant-TW">
<head>
  <meta charset="utf-8">
  <title>登入會員</title>
  <link rel="stylesheet" href="/_member/member.css">
</head>
<body data-tmf-member-page="login" data-tmf-site="einvoice">
  <header class="tmf-m-top">
    <div class="tmf-m-brand">Einvoice 會員</div>
    <span data-tmf-member-slot></span>
  </header>
  <main class="tmf-m-main">
    <section class="tmf-m-card">
      <h1>登入會員</h1>
      <form class="tmf-m-form" data-tmf-form="login" method="post" action="/member/login" novalidate>
        <p class="tmf-m-error" data-tmf-error role="alert" hidden></p>
        <label class="tmf-m-label" for="tmf-account">帳號或 Email</label>
        <input class="tmf-m-input" id="tmf-account" name="account" required>
        <label class="tmf-m-label" for="tmf-password">密碼</label>
        <input class="tmf-m-input" id="tmf-password" name="password" type="password" required>
        <button class="tmf-m-btn" type="submit">登入</button>
      </form>
      <p class="tmf-m-foot">還沒有帳號？ <a href="/member/register">免費註冊</a></p>
    </section>
  </main>
  <script src="/_member/member.js" defer></script>
</body>
</html>
""".encode("utf-8")

REGISTER_HTML = """<!DOCTYPE html>
<html lang="zh-Hant-TW">
<head>
  <meta charset="utf-8">
  <title>註冊會員</title>
  <link rel="stylesheet" href="/_member/member.css">
</head>
<body data-tmf-member-page="register" data-tmf-site="einvoice">
  <header class="tmf-m-top">
    <div class="tmf-m-brand">Einvoice 會員</div>
    <span data-tmf-member-slot></span>
  </header>
  <main class="tmf-m-main">
    <section class="tmf-m-card">
      <h1>註冊會員</h1>
      <form class="tmf-m-form" data-tmf-form="register" method="post" action="/member/register" novalidate>
        <label class="tmf-m-check">
          <input id="tmf-agree" name="agree" type="checkbox">
          我已閱讀並同意<a href="/member/terms">服務條款</a>與<a href="/member/privacy">隱私權政策</a>
        </label>
      </form>
    </section>
  </main>
  <script src="/_member/member.js" defer></script>
</body>
</html>
""".encode("utf-8")

MEMBER_JS = r"""
  function bindLogin(form) {
    form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var errorEl = qs("[data-tmf-error]", form);
      showError(errorEl, "");
      setBusy(form, true);
      api("/api/auth/login", {
        method: "POST",
        json: {
          account: (qs("[name=account]", form) || {}).value || "",
          password: (qs("[name=password]", form) || {}).value || "",
          next: nextFromQuery()
        }
      }).then(function (res) {
        setBusy(form, false);
      });
    });
  }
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
    var loginForm = qs("[data-tmf-form=login]");
    if (loginForm) bindLogin(loginForm);
    refreshMe();
  }
  function api(path, options) {
    return fetch(path, {
      method: "GET",
      credentials: "include"
    });
  }
""".encode("utf-8")

MEMBER_CSS = b".tmf-m-check{display:flex;gap:8px;align-items:flex-start;margin-top:8px;}\n.tmf-m-pill{padding:6px 12px;}\n"


def _free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _header_values(resp, name):
    return [v for k, v in resp["raw_headers"] if k.lower() == name.lower()]


class FakeHeaderMap:
    def __init__(self, pairs):
        self._pairs = list(pairs)

    def items(self):
        return list(self._pairs)

    def get(self, name, default=None):
        target = name.lower()
        for key, val in self._pairs:
            if key.lower() == target:
                return val
        return default

    def get_all(self, name):
        target = name.lower()
        values = [val for key, val in self._pairs if key.lower() == target]
        return values or None


class FakeProxyResp:
    def __init__(self, status, pairs, body=b"ok"):
        self.status = status
        self.headers = FakeHeaderMap(pairs)
        self._body = body

    def getheaders(self):
        return list(self.headers.items())

    def getheader(self, name, default=None):
        return self.headers.get(name, default)


class MemberRewriteUnitTests(unittest.TestCase):
    def test_login_html_gets_skip_link_and_home_nav(self):
        headers = [("Content-Type", "text/html; charset=utf-8")]
        out = serve.rewrite_proxied_member_body("/member/login", headers, LOGIN_HTML).decode("utf-8")
        self.assertIn("跳到主要內容", out)
        self.assertIn('href="#main"', out)
        self.assertIn('id="main"', out)
        self.assertRegex(out, r'href="/"')
        self.assertIn("技術教學", out)
        self.assertIn("開發者工具", out)
        self.assertNotIn("Einvoice 會員", out)
        self.assertIn("登入會員", out)

    def test_register_html_keeps_terms_as_whole_phrases(self):
        headers = [("Content-Type", "text/html; charset=utf-8")]
        out = serve.rewrite_proxied_member_body("/member/register", headers, REGISTER_HTML).decode("utf-8")
        self.assertIn("服務條款", out)
        self.assertIn("隱私權政策", out)
        self.assertRegex(out, r'tmf-m-check[\s\S]*<span')
        self.assertIn("跳到主要內容", out)

    def test_login_js_blocks_empty_submit_before_api(self):
        headers = [("Content-Type", "application/javascript; charset=utf-8")]
        out = serve.rewrite_proxied_member_body("/_member/member.js", headers, MEMBER_JS).decode("utf-8")
        login_fn = out[out.find("function bindLogin") : out.find("function refreshMe")]
        self.assertIn("請先填寫帳號與密碼", login_fn)
        api_at = login_fn.find("/api/auth/login")
        guard_at = login_fn.find("請先填寫帳號與密碼")
        self.assertGreater(api_at, 0)
        self.assertGreater(guard_at, 0)
        self.assertLess(guard_at, api_at)
        self.assertNotIn("帳號或密碼不正確", login_fn[guard_at : guard_at + 40])

    def test_member_js_auth_me_survives_navigation(self):
        headers = [("Content-Type", "application/javascript; charset=utf-8")]
        out = serve.rewrite_proxied_member_body("/_member/member.js", headers, MEMBER_JS).decode("utf-8")
        self.assertTrue(
            "keepalive" in out or "AbortError" in out or "pagehide" in out,
            "auth/me should tolerate fast navigation",
        )
        self.assertIn("renderSlot()", out[out.find("function boot") :])

    def test_member_css_terms_and_touch_targets(self):
        headers = [("Content-Type", "text/css; charset=utf-8")]
        out = serve.rewrite_proxied_member_body("/_member/member.css", headers, MEMBER_CSS).decode("utf-8")
        compact = out.replace(" ", "")
        self.assertTrue("white-space:nowrap" in compact or "nowrap" in compact)
        self.assertTrue("min-height:44px" in compact or "min-height:44" in compact)


class PublicCssTouchTests(unittest.TestCase):
    def test_header_controls_are_at_least_44px(self):
        css = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
        icon = re.search(r"\.icon-btn\{[^}]+\}", css)
        self.assertIsNotNone(icon)
        icon_body = icon.group(0).replace(" ", "")
        self.assertTrue("width:44px" in icon_body and "height:44px" in icon_body, icon_body)
        self.assertNotRegex(css, r"\.icon-btn,\.search-btn\{width:34px;height:34px\}")
        mobile = css[css.find("@media (max-width:640px)") :]
        search = re.search(r"\.search-btn\{[^}]+\}", mobile)
        self.assertIsNotNone(search)
        search_body = search.group(0).replace(" ", "")
        self.assertTrue("width:44px" in search_body or "height:44px" in search_body, search_body)
        self.assertRegex(css, r"\.hdr \.brand\{[^}]*min-height:\s*44px")

    def test_breadcrumb_links_meet_touch_target(self):
        css = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
        rule = re.search(r"\.crumbs a\{[^}]+\}", css)
        self.assertIsNotNone(rule)
        body = rule.group(0).replace(" ", "")
        self.assertTrue("min-height:44px" in body or "min-height:44" in body, body)


class NotFoundBuildTests(unittest.TestCase):
    def test_404_template_is_noindex_without_fixed_canonical(self):
        build = (ROOT / "build.py").read_text(encoding="utf-8")
        self.assertIn('page="404"', build)
        html = (ROOT / "public" / "404.html").read_text(encoding="utf-8")
        self.assertRegex(html, r'<meta name="robots" content="noindex')
        self.assertNotIn('rel="canonical" href="https://einvoice.tmfdesk.com/404.html"', html)
        self.assertNotIn('property="og:url" content="https://einvoice.tmfdesk.com/404.html"', html)
        self.assertNotIn("本文由 AI 協助生成", html)


class LiveServerR2Tests(unittest.TestCase):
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

    def _assert_site_security_headers(self, resp, path):
        self.assertEqual(_header_values(resp, "X-Frame-Options"), ["DENY"], path)
        self.assertEqual(
            _header_values(resp, "Strict-Transport-Security"),
            ["max-age=31536000; includeSubDomains"],
            path,
        )
        self.assertTrue(_header_values(resp, "Permissions-Policy"), path)
        csp = _header_values(resp, "Content-Security-Policy")
        self.assertEqual(len(csp), 1, path)
        self.assertIn("frame-ancestors 'none'", csp[0], path)
        self.assertEqual(_header_values(resp, "X-Content-Type-Options"), ["nosniff"], path)

    def test_member_login_and_register_send_security_headers(self):
        def fake_proxy(handler, parsed):
            html = LOGIN_HTML if "login" in (parsed.path or "") else REGISTER_HTML
            resp = FakeProxyResp(
                200,
                [
                    ("Content-Type", "text/html; charset=utf-8"),
                    ("Cache-Control", "no-store"),
                    ("Referrer-Policy", "same-origin"),
                    ("X-Content-Type-Options", "nosniff"),
                    ("X-Robots-Tag", "noindex, nofollow"),
                ],
                html,
            )
            handler._send_proxy_response(parsed.path or "/", resp, html)

        for path in ("/member/login", "/member/register"):
            with patch.object(serve.Handler, "_proxy_to_auth", fake_proxy):
                resp = self.request("GET", path)
            self.assertEqual(resp["status"], 200, path)
            self._assert_site_security_headers(resp, path)
            self.assertEqual(_header_values(resp, "Cache-Control"), ["no-store"], path)
            text = resp["body"].decode("utf-8")
            self.assertIn("跳到主要內容", text)
            self.assertNotIn("本文由 AI 協助生成", text)

    def test_missing_page_is_noindex_and_not_publicly_cached(self):
        resp = self.request("GET", "/this-page-does-not-exist-r2-qa/")
        self.assertEqual(resp["status"], 404)
        robots = _header_values(resp, "X-Robots-Tag")
        self.assertTrue(robots, "404 responses should send X-Robots-Tag")
        self.assertIn("noindex", robots[0])
        cache = _header_values(resp, "Cache-Control")
        self.assertTrue(cache)
        joined = ",".join(cache).lower()
        self.assertTrue("no-store" in joined or "no-cache" in joined, cache)
        self.assertNotIn("max-age=300", joined)
        html = resp["body"].decode("utf-8")
        self.assertRegex(html, r'<meta name="robots" content="noindex')
        self.assertNotIn("https://einvoice.tmfdesk.com/404.html", html)

    def test_home_still_has_security_headers_and_public_cache(self):
        resp = self.request("GET", "/")
        self.assertEqual(resp["status"], 200)
        self._assert_site_security_headers(resp, "/")
        self.assertEqual(
            _header_values(resp, "Cache-Control"),
            ["public, max-age=300, stale-while-revalidate=60"],
        )


if __name__ == "__main__":
    unittest.main()
