#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第 9 輪 QA：文章頁 320px 頁首溢出、未版本化圖片 HSTS 快取。"""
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

HSTS = "max-age=31536000; includeSubDomains"
ASSET_IMAGES = (
    "/assets/apple-touch-icon.png",
    "/assets/icon-192.png",
    "/assets/icon-512.png",
    "/assets/favicon.svg",
)
ARTICLE_PATHS = (
    "/articles/ecpay-einvoice-api-tutorial/",
    "/articles/newebpay-mpg-tutorial/",
    "/articles/ecpay-checkmacvalue-guide/",
)
CSS_PATHS = (
    ROOT / "static" / "style.css",
    ROOT / "public" / "assets" / "style.css",
)


def _free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _header_values(resp, name):
    return [v for k, v in resp["raw_headers"] if k.lower() == name.lower()]


def _css_blocks(css, opener):
    blocks = []
    start = 0
    while True:
        idx = css.find(opener, start)
        if idx < 0:
            break
        brace = css.find("{", idx)
        if brace < 0:
            break
        depth = 0
        for i, ch in enumerate(css[brace:], brace):
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    blocks.append(css[brace + 1 : i])
                    start = i + 1
                    break
        else:
            break
    return blocks


def _rule_padding(block, selector):
    compact_sel = re.sub(r"\s+", "", selector)
    for raw_sel, body in re.findall(r"([^{}]+)\{([^{}]+)\}", block):
        sels = [re.sub(r"\s+", "", s) for s in raw_sel.split(",")]
        if compact_sel in sels:
            m = re.search(r"padding\s*:\s*([^;]+)", body)
            if m:
                return re.sub(r"\s+", "", m.group(1))
            ml = re.search(r"padding-left\s*:\s*([^;]+)", body)
            mr = re.search(r"padding-right\s*:\s*([^;]+)", body)
            if ml or mr:
                return "%s/%s" % (
                    re.sub(r"\s+", "", (ml.group(1) if ml else "")),
                    re.sub(r"\s+", "", (mr.group(1) if mr else "")),
                )
    return None


def _article_header_padding_is_narrow(css, max_width, expected_padding):
    article_base = None
    base_match = re.search(
        r"\.pg-article\s+\.hdr-in\s*\{([^}]+)\}",
        css,
    )
    if base_match and re.search(r"padding", base_match.group(1)):
        article_base = base_match.group(1)
    media_ok = False
    for opener in (
        "@media (max-width:%spx)" % max_width,
        "@media (max-width: %spx)" % max_width,
        "@container page (max-width:%spx)" % max_width,
        "@container page (max-width: %spx)" % max_width,
    ):
        for block in _css_blocks(css, opener):
            pad = _rule_padding(block, ".pg-article .hdr-in")
            if pad in (expected_padding, "0" + expected_padding[1:] if expected_padding.startswith("0 ") else expected_padding):
                media_ok = True
            compact_pad = (pad or "").replace(" ", "")
            expect_compact = expected_padding.replace(" ", "")
            if compact_pad == expect_compact:
                media_ok = True
    if article_base is None:
        return True
    return media_ok


class ArticleHeaderNarrowR9Tests(unittest.TestCase):
    def test_article_header_padding_does_not_override_320_rules(self):
        for path in CSS_PATHS:
            css = path.read_text(encoding="utf-8")
            self.assertTrue(
                _article_header_padding_is_narrow(css, 640, "0 14px"),
                "%s: 文章頁首在 640px 以下必須改用與全站相同的窄螢幕左右內距" % path.name,
            )
            self.assertTrue(
                _article_header_padding_is_narrow(css, 340, "0 10px"),
                "%s: 文章頁首在 340px 以下必須改用 10px 左右內距" % path.name,
            )
            self.assertNotIn("本文由 AI 協助生成", css)

    def test_built_article_html_keeps_red_line_clear(self):
        html = (
            ROOT / "public" / "articles" / "ecpay-einvoice-api-tutorial" / "index.html"
        ).read_text(encoding="utf-8")
        self.assertIn('class="pg-article"', html)
        self.assertNotIn("本文由 AI 協助生成", html)
        site = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
        self.assertNotEqual(str(site.get("asset_version", "1")), "25")


class ArticleHeaderViewportR9Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise unittest.SkipTest("需要 Playwright")
        cls._sync_playwright = sync_playwright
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
        cls._pw = cls._sync_playwright().start()
        cls._browser = cls._pw.chromium.launch(headless=True)

    @classmethod
    def tearDownClass(cls):
        browser = getattr(cls, "_browser", None)
        if browser is not None:
            browser.close()
        pw = getattr(cls, "_pw", None)
        if pw is not None:
            pw.stop()
        httpd = getattr(cls, "httpd", None)
        if httpd is not None:
            httpd.shutdown()
            httpd.server_close()

    def _measure(self, path, width):
        page = self._browser.new_page(viewport={"width": width, "height": 720})
        try:
            page.goto("http://127.0.0.1:%s%s" % (self.port, path), wait_until="domcontentloaded")
            return page.evaluate(
                """() => {
                  const menu = document.querySelector('.menu-btn, [data-menu-toggle], .hdr-act .icon-btn:last-child');
                  const hdr = document.querySelector('.hdr-in');
                  const menuBox = menu ? menu.getBoundingClientRect() : null;
                  const cs = hdr ? getComputedStyle(hdr) : null;
                  return {
                    innerWidth: window.innerWidth,
                    scrollWidth: document.documentElement.scrollWidth,
                    menuRight: menuBox ? menuBox.right : null,
                    padLeft: cs ? cs.paddingLeft : null,
                    padRight: cs ? cs.paddingRight : null
                  };
                }"""
            )
        finally:
            page.close()

    def test_article_pages_keep_320_header_inside_viewport(self):
        home = self._measure("/", 320)
        self.assertEqual(home["scrollWidth"], 320)
        self.assertLessEqual(home["menuRight"], 320)
        for path in ARTICLE_PATHS:
            data = self._measure(path, 320)
            self.assertEqual(data["innerWidth"], 320, path)
            self.assertLessEqual(data["scrollWidth"], 320, path)
            self.assertIsNotNone(data["menuRight"], path)
            self.assertLessEqual(data["menuRight"], 320, path)
            self.assertEqual(data["padLeft"], "10px", path)
            self.assertEqual(data["padRight"], "10px", path)

    def test_article_pages_keep_360_header_inside_viewport(self):
        data = self._measure("/articles/ecpay-einvoice-api-tutorial/", 360)
        self.assertLessEqual(data["scrollWidth"], 360)
        self.assertLessEqual(data["menuRight"], 360)


class BareAssetImageHstsR9Tests(unittest.TestCase):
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

    def test_unversioned_asset_images_are_not_stored_by_shared_caches(self):
        self.assertEqual(serve.SITE_HSTS, HSTS)
        self.assertGreaterEqual(serve.STATIC_ETAG_GENERATION, 6)
        for path in ASSET_IMAGES:
            resp = self.request("GET", path)
            self.assertEqual(resp["status"], 200, path)
            self.assertEqual(_header_values(resp, "Strict-Transport-Security"), [HSTS], path)
            cache = ",".join(_header_values(resp, "Cache-Control")).lower()
            self.assertIn("no-store", cache, path)
            self.assertNotIn("max-age=86400", cache, path)
            cdn = ",".join(_header_values(resp, "CDN-Cache-Control")).lower()
            cf_cdn = ",".join(_header_values(resp, "Cloudflare-CDN-Cache-Control")).lower()
            self.assertIn("no-store", cdn, path)
            self.assertIn("no-store", cf_cdn, path)
            etag = _header_values(resp, "ETag")
            self.assertTrue(etag, path)
            self.assertIn(str(serve.STATIC_ETAG_GENERATION), etag[0], path)
            cached = self.request("GET", path, headers={"If-None-Match": etag[0]})
            self.assertEqual(cached["status"], 304, path)
            self.assertEqual(_header_values(cached, "Strict-Transport-Security"), [HSTS], path)
            self.assertIn("no-store", ",".join(_header_values(cached, "Cache-Control")).lower(), path)

    def test_versioned_asset_images_keep_include_subdomains(self):
        site = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
        version = str(site.get("asset_version", "1"))
        for path in ASSET_IMAGES:
            url = path + "?v=" + version
            resp = self.request("GET", url)
            self.assertEqual(resp["status"], 200, url)
            self.assertEqual(_header_values(resp, "Strict-Transport-Security"), [HSTS], url)
            cache = ",".join(_header_values(resp, "Cache-Control")).lower()
            self.assertNotIn("max-age=86400", cache, url)
            etag = _header_values(resp, "ETag")
            self.assertTrue(etag, url)
            self.assertIn(str(serve.STATIC_ETAG_GENERATION), etag[0], url)


if __name__ == "__main__":
    unittest.main()
