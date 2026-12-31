#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第一輪 UX：手機首屏、入口卡、精簡特色、服務商篩選卡。"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME_SRC = ROOT / "content" / "pages" / "home.html"
CSS = ROOT / "static" / "style.css"
BUILD = ROOT / "build.py"
APP_JS = ROOT / "static" / "app.js"
PUBLIC_HOME = ROOT / "public" / "index.html"
AI_LABEL = "本文由 AI 協助生成"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class HeroCopyAndCtaTests(unittest.TestCase):
    def test_hero_uses_two_line_title_and_short_eyebrow(self):
        home = _read(HOME_SRC)
        self.assertIn("電子發票 · 金流 · 物流", home)
        self.assertNotIn("台灣電子發票 · 金流 · 物流 串接技術筆記", home)
        self.assertIn("電子發票與金流串接", home)
        self.assertIn("不再複雜。", home)
        self.assertNotIn("讓電子發票與金流串接，", home)
        self.assertIn("從 API 實作到正式上線，一次掌握。", home)
        self.assertNotIn("為台灣自架網站打造可靠的交易系統", home)
        self.assertRegex(
            home,
            r'<h1[^>]*id="main-title"[^>]*>[\s\S]*電子發票與金流串接[\s\S]*<br[\s\S]*不再複雜。',
        )

    def test_three_cta_cards_keep_routes_counts_and_icons(self):
        home = _read(HOME_SRC)
        self.assertIn('class="hero-cta"', home)
        self.assertIn('href="/tools/"', home)
        self.assertIn('href="/articles/"', home)
        self.assertIn('href="/services/"', home)
        self.assertIn("hero-cta-card is-primary", home)
        self.assertEqual(home.count("hero-cta-card"), 3)
        self.assertIn("{{tool_count}}", home)
        self.assertIn("{{article_count}}", home)
        self.assertIn("{{icon_wrench}}", home)
        self.assertIn("{{icon_book}}", home)
        self.assertIn("{{icon_plug}}", home)
        self.assertIn("{{icon_arrow}}", home)
        self.assertIn("免費工具", home)
        self.assertIn("串接教學", home)
        self.assertIn("代串接服務", home)

    def test_feature_rows_are_compact(self):
        home = _read(HOME_SRC)
        self.assertIn("實作導向", home)
        self.assertIn("多語言範例", home)
        self.assertIn("測試與上線", home)
        self.assertIn("參數、檢查碼、加密與回傳", home)
        self.assertIn("{{languages}}", home)
        self.assertIn("測試驗證、正式環境切換", home)
        self.assertNotIn("完整 API 串接範例：參數組成、檢查碼、加密與回傳處理", home)
        self.assertNotIn("先在測試環境驗證，再切換正式環境的金鑰與網址", home)


class BuildAndScriptCopyTests(unittest.TestCase):
    def test_build_injects_cta_icons_and_zh_flow_labels(self):
        build = _read(BUILD)
        self.assertIn('{{icon_wrench}}', build)
        self.assertIn('icon("wrench")', build)
        self.assertIn('icon("book")', build)
        self.assertIn('icon("plug")', build)
        self.assertIn('icon("arrow")', build)
        self.assertIn("API 串接流程", build)
        self.assertIn("步驟 6 / 6", build)
        self.assertIn(">請求<", build)
        self.assertIn(">回應<", build)
        self.assertNotIn("API Integration Flow", build)
        self.assertNotIn("STEP 6 / 6", build)
        self.assertIn("/articles/?provider=", build)
        self.assertIn("pv-card", build)
        self.assertIn("篇", build)

    def test_app_js_flow_steps_use_traditional_chinese_labels(self):
        app = _read(APP_JS)
        self.assertIn('"步驟 "', app)
        self.assertNotIn('"STEP "', app)
        self.assertIn("請求／回應", app)
        self.assertNotIn("Request / Response", app)
        self.assertIn("order.created", app)
        self.assertIn("invoice.issued · shipment.created", app)
        self.assertIn("data-flow-mode", app)


class CssMobileErgonomicsTests(unittest.TestCase):
    def test_mobile_title_and_cta_layout(self):
        css = _read(CSS)
        self.assertIn(".hero-cta-card .ic", css)
        self.assertRegex(css, r"\.hero-cta-card\{[^}]*min-height:\s*5[2-9]px")
        mobile = css[css.find("@media (max-width:640px)") :]
        self.assertTrue(
            "hero-cta" in mobile and ("1fr 1fr" in css or "repeat(2" in css),
            "mobile CTA should place secondary cards side by side",
        )
        self.assertIn("hero-cta-card.is-primary", css)
        container = css[css.find("@container page (max-width:640px)") :]
        self.assertIn(".hero h1", container)
        self.assertRegex(container, r"\.hero h1\{[^}]*font-size:\s*(30|31|32)px")

    def test_touch_targets_and_provider_cards(self):
        css = _read(CSS)
        self.assertRegex(css, r"\.fx-code-tg\{[^}]*min-height:\s*4[4-9]px")
        self.assertIn("a.pv-name", css)
        self.assertRegex(css, r"a\.pv-name\{[^}]*min-height:\s*4[4-9]px")
        self.assertIn("pv-card", css)

    def test_no_ai_disclaimer_in_changed_sources(self):
        for path in (HOME_SRC, CSS, BUILD, APP_JS):
            self.assertNotIn(AI_LABEL, _read(path), path.name)


class BuiltHomepageTests(unittest.TestCase):
    def test_built_home_has_new_ux_and_keeps_tracking_hooks(self):
        if not PUBLIC_HOME.is_file():
            self.skipTest("尚未產生 public/index.html")
        home = _read(PUBLIC_HOME)
        self.assertIn("電子發票與金流串接", home)
        self.assertIn("不再複雜。", home)
        self.assertIn('class="hero-cta"', home)
        self.assertIn("hero-cta-card is-primary", home)
        self.assertIn('href="/tools/"', home)
        self.assertIn('href="/articles/"', home)
        self.assertIn('href="/services/"', home)
        self.assertRegex(home, r"hero-cta-card is-primary[\s\S]*?<svg")
        self.assertIn("API 串接流程", home)
        self.assertIn("步驟 6 / 6", home)
        self.assertIn("/articles/?provider=", home)
        self.assertIn("pv-card", home)
        self.assertNotIn(AI_LABEL, home)
        self.assertNotIn("API Integration Flow", home)
        self.assertIsNone(re.search(r"\{\{[a-z_]+\}\}", home))


if __name__ == "__main__":
    unittest.main()
