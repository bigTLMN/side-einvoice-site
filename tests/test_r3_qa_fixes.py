#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第 3 輪 QA：縮放版面、320 頁首、選單焦點、JSON-LD、會員統計腳本、404.html、首頁 CSS。"""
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import serve  # noqa: E402


MEMBER_JS = r"""
  function boot() {
    var page = document.body && document.body.getAttribute("data-tmf-member-page");
    renderSlot();
    refreshMe().then(function () {
      if (page === "account") loadAccount();
      if (page === "result") loadResult();
    });
  }
  function refreshMe() {
    return api("/api/auth/me").then(function (res) {
      if (res.ok && res.data) state.me = res.data;
      renderSlot();
      return state.me;
    });
  }
  function api(path, options) {
    var opts = options || {};
    return fetch(path, {
      method: opts.method || "GET",
      credentials: "include",
      keepalive: path === "/api/auth/me",
    });
  }
  function bindLogin(form) {}
""".encode("utf-8")

LOGIN_HTML = """<!DOCTYPE html>
<html lang="zh-Hant-TW">
<head><title>登入會員</title></head>
<body data-tmf-member-page="login">
  <h1>登入會員</h1>
  <script src="/_member/member.js" defer></script>
  <script type="module" src="https://static.cloudflareinsights.com/beacon.min.js/v1" data-cf-beacon='{"token":"x"}'></script>
  <script type="module" src="https://static.cloudflareinsights.com/beacon.min.js/v1" data-cf-beacon='{"token":"x"}'></script>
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


def _ld_blocks(html):
    return [json.loads(x) for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, flags=re.S)]


class MemberRewriteR3Tests(unittest.TestCase):
    def test_auth_me_is_deferred_across_fast_navigation(self):
        headers = [("Content-Type", "application/javascript; charset=utf-8")]
        out = serve.rewrite_proxied_member_body("/_member/member.js", headers, MEMBER_JS).decode("utf-8")
        self.assertIn("pagehide", out)
        self.assertTrue("setTimeout" in out or "tmfScheduleMe" in out)
        boot = out[out.find("function boot") :]
        self.assertIn("renderSlot()", boot)

    def test_member_html_drops_duplicate_cloudflare_beacons(self):
        headers = [("Content-Type", "text/html; charset=utf-8")]
        out = serve.rewrite_proxied_member_body("/member/login", headers, LOGIN_HTML).decode("utf-8")
        self.assertEqual(out.count("static.cloudflareinsights.com/beacon.min.js"), 0)
        self.assertIn("登入會員", out)
        self.assertNotIn("本文由 AI 協助生成", out)


class LayoutAndSeoBuildTests(unittest.TestCase):
    def test_css_reflows_when_layout_width_shrinks(self):
        css = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
        self.assertIn("container-type:inline-size", css.replace(" ", ""))
        self.assertRegex(css, r"@container[^{]*max-width:\s*1100px")
        self.assertRegex(css, r"@container[^{]*max-width:\s*899px")
        compact = css.replace(" ", "")
        self.assertTrue(
            "brand-name-xs" in compact or "發票筆記" in css,
            "320px header needs a complete short brand",
        )

    def test_mobile_menu_traps_focus(self):
        app = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIn("data-menu-toggle", app)
        self.assertTrue("inert" in app or "focus" in app)
        menu = app[app.find("data-menu-toggle") : app.find("data-menu-toggle") + 2500]
        self.assertIn("Tab", menu)
        self.assertTrue("mnav" in menu or "#mnav" in app)

    def test_article_and_about_jsonld(self):
        article = (ROOT / "public" / "articles" / "ecpay-einvoice-api-tutorial" / "index.html").read_text(encoding="utf-8")
        tech = next(x for x in _ld_blocks(article) if x.get("@type") == "TechArticle")
        self.assertTrue(tech.get("image"))
        self.assertIn("/og.png", tech["image"] if isinstance(tech["image"], str) else tech["image"][0])

        compare = (ROOT / "public" / "compare" / "ecpay-vs-newebpay" / "index.html").read_text(encoding="utf-8")
        art = next(x for x in _ld_blocks(compare) if x.get("@type") == "Article")
        self.assertTrue(art.get("image"))

        about = (ROOT / "public" / "about" / "index.html").read_text(encoding="utf-8")
        types = {x.get("@type") for x in _ld_blocks(about)}
        self.assertTrue(types & {"AboutPage", "WebPage"})
        self.assertIn("BreadcrumbList", types)

        home = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        org = next(x for x in _ld_blocks(home) if x.get("@type") == "Organization")
        logo = org.get("logo")
        logo_url = logo if isinstance(logo, str) else (logo or {}).get("url", "")
        self.assertTrue(logo_url.endswith(".png"), logo_url)
        self.assertNotIn(".svg", logo_url)

    def test_home_does_not_load_calculator_css(self):
        home = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("fee-calculator.css", home)
        self.assertIn("fc-entry", home)
        css = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
        self.assertIn(".fc-entry", css)
        calc = (ROOT / "public" / "pricing-calculator" / "index.html").read_text(encoding="utf-8")
        self.assertIn("fee-calculator.css", calc)


class LiveServerR3Tests(unittest.TestCase):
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

    def request(self, method, path):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(method, path)
        resp = conn.getresponse()
        data = resp.read()
        result = {"status": resp.status, "body": data, "raw_headers": list(resp.getheaders())}
        conn.close()
        return result

    def test_direct_404_html_is_not_found_and_uncached(self):
        resp = self.request("GET", "/404.html")
        self.assertEqual(resp["status"], 404)
        cache = ",".join(_header_values(resp, "Cache-Control")).lower()
        self.assertTrue("no-store" in cache or "no-cache" in cache, cache)
        self.assertNotIn("max-age=300", cache)
        robots = _header_values(resp, "X-Robots-Tag")
        self.assertTrue(robots)
        self.assertIn("noindex", robots[0])
        html = resp["body"].decode("utf-8")
        self.assertRegex(html, r'<meta name="robots" content="noindex')
        self.assertNotIn("本文由 AI 協助生成", html)


if __name__ == "__main__":
    unittest.main()
