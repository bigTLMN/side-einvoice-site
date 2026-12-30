#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第 12 輪 QA：混合比例欄位、錯誤訊息、搜尋焦點、JSON 驗證狀態、文章篩選。"""
from __future__ import annotations

import json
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

GW_JS = ROOT / "static" / "gateway-compare.js"
APP_JS = ROOT / "static" / "app.js"
TOOL_UI = ROOT / "static" / "tool-ui.js"
SITE_JSON = ROOT / "site.json"


def _free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


class SourceR12Tests(unittest.TestCase):
    def test_asset_version_bumped(self):
        site = json.loads(SITE_JSON.read_text(encoding="utf-8"))
        self.assertNotEqual(str(site.get("asset_version", "1")), "27")

    def test_mix_visibility_updates_before_validation_returns(self):
        src = GW_JS.read_text(encoding="utf-8")
        hidden_at = src.find("mixBox.hidden = method !== \"mix\"")
        fail_total_at = src.find("混合情境的比例合計需為 100%")
        self.assertGreater(hidden_at, 0)
        self.assertGreater(fail_total_at, 0)
        self.assertLess(hidden_at, fail_total_at)

    def test_mix_total_error_keeps_three_decimals(self):
        src = GW_JS.read_text(encoding="utf-8")
        self.assertNotIn(
            'fmt(total, Math.abs(total - Math.round(total)) > 1e-9 ? 1 : 0)',
            src,
        )
        self.assertIn("toFixed(3)", src)

    def test_fail_marks_the_invalid_field(self):
        src = GW_JS.read_text(encoding="utf-8")
        self.assertIn("function fail(msg, fields)", src)
        self.assertNotIn('amountEl.setAttribute("aria-invalid", "true");\n      ["ecpay-monthly"', src)

    def test_search_closes_menu_and_skips_menu_tab_trap(self):
        src = APP_JS.read_text(encoding="utf-8")
        self.assertIn("closeMenu()", src[src.find("function openSearch"):src.find("function closeSearch")])
        trap = src[src.find("if (!menuIsOpen() || e.key !== \"Tab\")"):]
        self.assertIn("sd && !sd.hidden", trap[:400])

    def test_json_input_clears_stale_validation(self):
        src = TOOL_UI.read_text(encoding="utf-8")
        block = src[src.find("function initJsonfmt"):src.find("/* ---------- URL Encode")]
        self.assertIn('#jf-in', block)
        self.assertIn('addEventListener("input"', block)
        self.assertIn("resetOutput(tool)", block)

    def test_article_filters_validate_provider_and_lang(self):
        src = APP_JS.read_text(encoding="utf-8")
        init = src[src.find('["provider", "lang"]'):src.find('if (params.get("q"))')]
        self.assertIn("data-value", init)
        self.assertIn(".fchip", init)


class BrowserR12Tests(unittest.TestCase):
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

    def _page(self, path, width=1440, height=844):
        page = self._browser.new_page(viewport={"width": width, "height": height})
        page.goto("http://127.0.0.1:%s%s" % (self.port, path), wait_until="domcontentloaded")
        return page

    def test_mix_fields_stay_editable_after_switching_back(self):
        page = self._page("/compare/ecpay-vs-newebpay/")
        try:
            page.select_option("#gw-method", "mix")
            page.fill("#gw-mix-credit", "0")
            page.select_option("#gw-method", "credit")
            page.select_option("#gw-method", "mix")
            self.assertFalse(page.locator("#gw-mix").is_hidden())
            self.assertTrue(page.locator("#gw-mix-credit").is_visible())
            self.assertIn("40", page.locator("#gw-error").inner_text())
            page.fill("#gw-mix-credit", "60")
            self.assertTrue(page.locator("#gw-error").is_hidden())
        finally:
            page.close()

    def test_mix_total_error_does_not_round_to_100(self):
        page = self._page("/compare/ecpay-vs-newebpay/")
        try:
            page.select_option("#gw-method", "mix")
            page.fill("#gw-mix-credit", "59.99")
            msg = page.locator("#gw-error").inner_text()
            self.assertIn("99.99", msg)
            self.assertNotIn("100.0%", msg)
            self.assertNotRegex(msg, r"目前為 100%")
        finally:
            page.close()

    def test_mix_total_error_marks_ratio_fields_not_amount(self):
        page = self._page("/compare/ecpay-vs-newebpay/")
        try:
            page.select_option("#gw-method", "mix")
            page.fill("#gw-mix-credit", "59.99")
            self.assertNotEqual(page.locator("#gw-amount").get_attribute("aria-invalid"), "true")
            credit_invalid = page.locator("#gw-mix-credit").get_attribute("aria-invalid")
            group_invalid = page.locator("#gw-mix").get_attribute("aria-invalid")
            self.assertTrue(credit_invalid == "true" or group_invalid == "true")
            described = (
                page.locator("#gw-mix-credit").get_attribute("aria-describedby")
                or page.locator("#gw-mix").get_attribute("aria-describedby")
                or ""
            )
            self.assertIn("gw-error", described)
        finally:
            page.close()

    def test_mobile_search_keeps_tab_focus_inside_dialog(self):
        page = self._page("/articles/", width=375, height=844)
        try:
            page.click("[data-menu-toggle]")
            page.keyboard.press("Control+K")
            page.fill("#sd-q", "綠界")
            page.wait_for_selector("#sd-list .sd-item", timeout=5000)
            page.keyboard.press("Tab")
            active = page.evaluate("() => document.activeElement && (document.activeElement.getAttribute('aria-label') || document.activeElement.id || document.activeElement.className)")
            self.assertNotIn("關閉選單", str(active))
            in_dialog = page.evaluate("() => !!(document.activeElement && document.activeElement.closest('#search'))")
            self.assertTrue(in_dialog, active)
        finally:
            page.close()

    def test_json_edit_clears_previous_valid_result(self):
        page = self._page("/tools/json-formatter/")
        try:
            page.fill("#jf-in", "{}")
            page.click("[data-jf-validate]")
            page.wait_for_selector("[data-result]:not([hidden])")
            self.assertIn("語法有效", page.locator("#jf-out").inner_text())
            page.fill("#jf-in", "{")
            out = page.locator("#jf-out").inner_text()
            result_hidden = page.locator("[data-result]").is_hidden()
            self.assertTrue(result_hidden or "語法有效" not in out)
            self.assertTrue(page.locator("[data-copy='jf-out']").is_hidden())
            self.assertNotEqual(page.locator("#jf-out").inner_text().strip(), "語法有效。")
        finally:
            page.close()

    def test_unknown_provider_and_lang_are_ignored(self):
        for query in ("provider=unknown", "lang=unknown"):
            page = self._page("/articles/?" + query)
            try:
                page.wait_for_function("() => document.querySelector('.kb-count') && document.querySelector('.kb-count').textContent.indexOf('17') >= 0")
                self.assertNotIn(query, page.url)
                pressed = page.locator('.fchip[aria-pressed="true"]').count()
                self.assertEqual(pressed, 0, query)
                self.assertIn("17", page.locator(".kb-count").inner_text())
            finally:
                page.close()

    def test_valid_provider_survives_invalid_lang(self):
        page = self._page("/articles/?provider=ecpay&lang=unknown")
        try:
            page.wait_for_selector('.fchip[data-filter="provider"][data-value="ecpay"][aria-pressed="true"]')
            self.assertIn("provider=ecpay", page.url)
            self.assertNotIn("lang=unknown", page.url)
        finally:
            page.close()


if __name__ == "__main__":
    unittest.main()
