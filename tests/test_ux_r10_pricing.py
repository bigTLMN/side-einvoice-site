#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第十輪 UX：加值中心費率試算頁手機首屏、標題與觸控尺寸。"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FEECALC = ROOT / "sitekit" / "feecalc.py"
CSS = ROOT / "static" / "fee-calculator.css"
STYLE = ROOT / "static" / "style.css"
JS = ROOT / "static" / "fee-calculator.js"
PUBLIC = ROOT / "public" / "pricing-calculator" / "index.html"
AI_LABEL = "本文由 AI 協助生成"
H1 = "加值中心費率比較試算"
OLD_H1 = "電子發票加值中心費率比較＋月發票張數試算器"
SEO_TITLE = "電子發票加值中心費率比較與月張數試算器"
LEAD = "輸入每月開立張數與需求，比較 ezPay、綠界、光貿的公開費率與估算月費。"
OLD_LEAD = "輸入每月預計開立的發票張數，並勾選 B2C、B2B 或 API 串接需求"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _body() -> str:
    import sys

    sys.path.insert(0, str(ROOT))
    from sitekit.feecalc import body

    return body()


def _hero(html: str) -> str:
    match = re.search(r'<section class="page-hero">([\s\S]*?)</section>', html)
    if not match:
        raise AssertionError("missing pricing-calculator page hero")
    return match.group(1)


def _css_rules(css: str, selector: str) -> list[str]:
    return re.findall(re.escape(selector) + r"\{([^}]*)\}", css)


def _decl(block: str, prop: str) -> str:
    match = re.search(r"(?:^|;)" + re.escape(prop) + r":\s*([^;]+)", block)
    if not match:
        raise AssertionError("missing CSS declaration: %s" % prop)
    return match.group(1).strip()


def _css_decl(css: str, selector: str, prop: str) -> str:
    for block in _css_rules(css, selector):
        if re.search(r"(?:^|;)" + re.escape(prop) + r":", block):
            return _decl(block, prop)
    raise AssertionError("missing CSS rule: %s { %s }" % (selector, prop))


def _r10(css: str) -> str:
    marker = "/* R10 pricing"
    idx = css.find(marker)
    if idx < 0:
        raise AssertionError("missing R10 pricing CSS block")
    return css[idx:]


def _px(value: str) -> float:
    match = re.search(r"([0-9.]+)px", value)
    if not match:
        raise AssertionError("expected px value, got %s" % value)
    return float(match.group(1))


class PricingHeroSourceTests(unittest.TestCase):
    def test_heading_is_shorter_and_keeps_compare_meaning(self):
        html = _body()
        src = _read(FEECALC)
        self.assertIn('H1 = "%s"' % H1, src)
        self.assertIn("<h1>%s</h1>" % H1, html)
        self.assertNotIn(OLD_H1, html)
        self.assertIn("費率比較", H1)
        self.assertIn("試算", H1)
        self.assertLessEqual(len(H1), 12)
        self.assertIn('TITLE = "%s"' % SEO_TITLE, src)

    def test_hero_lead_is_concise_and_disclaimer_stays(self):
        html = _body()
        hero = _hero(html)
        lead = re.search(r'<p class="lead">([\s\S]*?)</p>', hero)
        self.assertIsNotNone(lead)
        self.assertEqual(lead.group(1), LEAD)
        self.assertNotIn(OLD_LEAD, hero)
        self.assertLessEqual(len(LEAD), 42)
        self.assertIn("參考公開費率／實際以各家官網最新公告為準", hero)
        self.assertIn("查詢基準日：", hero)
        self.assertIn('class="fc-baseline"', hero)
        self.assertIn("電子發票", hero)

    def test_calculator_inputs_and_results_stay(self):
        html = _body()
        self.assertIn('id="fc-volume"', html)
        self.assertIn('id="fc-range"', html)
        self.assertIn('id="fc-results"', html)
        self.assertIn('id="fc-summary"', html)
        for n in ("50", "300", "1000", "3000", "10000"):
            self.assertIn('data-fc-preset="%s"' % n, html)
        for v in ("b2c", "b2b", "api"):
            self.assertIn('name="fc-need" value="%s"' % v, html)
        self.assertIn("data-fc-provider=\"ezpay\"", html)
        self.assertIn("data-fc-provider=\"ecpay\"", html)
        self.assertIn("data-fc-provider=\"amego\"", html)
        volume_at = html.find('id="fc-volume"')
        results_at = html.find('id="fc-results"')
        self.assertGreater(volume_at, 0)
        self.assertGreater(results_at, volume_at)


class PricingCssTests(unittest.TestCase):
    def test_hero_spacing_is_tighter_so_input_appears_sooner(self):
        r10 = _r10(_read(CSS))
        self.assertRegex(r10, r"\.pg-pricing-calculator \.page-hero \.wrap\{[^}]*padding-top:\s*(1[6-9]|2[0-8])px")
        self.assertRegex(r10, r"\.pg-pricing-calculator \.page-hero \.wrap\{[^}]*padding-bottom:\s*(1[2-9]|2[0-4])px")
        mobile = r10[r10.find("@media (max-width:640px)") :]
        self.assertRegex(mobile, r"\.pg-pricing-calculator \.page-hero \.wrap\{[^}]*padding-top:\s*(1[0-6])px")
        self.assertRegex(mobile, r"\.pg-pricing-calculator \.page-hero \.wrap\{[^}]*padding-bottom:\s*(1[0-8])px")
        self.assertRegex(mobile, r"\.pg-pricing-calculator \.page-hero h1\{[^}]*font-size:\s*2[4-6]px")
        self.assertRegex(r10, r"\.pg-pricing-calculator \.fc-page\{[^}]*padding-top:\s*(1[0-6]|[8-9])px")
        self.assertRegex(r10, r"@media \(max-width:390px\)")

    def test_touch_targets_are_at_least_44px(self):
        r10 = _r10(_read(CSS))
        self.assertGreaterEqual(_px(_css_decl(r10, ".pg-pricing-calculator .fc-chip", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r10, ".pg-pricing-calculator .fc-check", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r10, ".pg-pricing-calculator .fc-input", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r10, ".pg-pricing-calculator .fc-range", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r10, ".pg-pricing-calculator .fc-src", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r10, ".pg-pricing-calculator .crumbs a", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r10, ".pg-pricing-calculator .fc-page a,.pg-pricing-calculator .ftr a,.pg-pricing-calculator .ftr .brand", "min-height")), 44)
        self.assertRegex(r10, r"\.pg-pricing-calculator \.fc-baseline\{[^}]*white-space:\s*nowrap")

    def test_page_stays_within_viewport_and_does_not_change_other_pages(self):
        r10 = _r10(_read(CSS))
        self.assertRegex(r10, r"\.pg-pricing-calculator \.page-hero,.pg-pricing-calculator \.fc-page\{[^}]*max-width:\s*100%")
        self.assertNotRegex(r10, r"overflow-x:\s*scroll")
        self.assertNotIn(".pg-gateway-compare", r10)
        style = _read(STYLE)
        self.assertNotIn("R10 pricing", style)

    def test_no_ai_disclaimer_in_changed_sources(self):
        for path in (FEECALC, CSS, JS):
            text = _read(path)
            self.assertNotIn(AI_LABEL, text, path.name)
            self.assertNotIn("AI 協助", text, path.name)
            self.assertNotIn("AI 生成", text, path.name)


class BuiltPricingPageTests(unittest.TestCase):
    def test_built_page_has_compact_hero_and_zero_ai_label(self):
        if not PUBLIC.is_file():
            self.skipTest("尚未產生 public/pricing-calculator/index.html")
        html = _read(PUBLIC)
        self.assertIn("<h1>%s</h1>" % H1, html)
        hero = _hero(html)
        self.assertNotIn(OLD_H1, hero)
        self.assertIn(LEAD, hero)
        self.assertIn('id="fc-volume"', html)
        self.assertIn('id="fc-results"', html)
        self.assertIn('lang="zh-Hant-TW"', html)
        self.assertIn('class="pg-pricing-calculator"', html)
        self.assertNotIn(AI_LABEL, html)
        self.assertNotIn("AI 協助", html)
        self.assertNotIn("AI 生成", html)
        self.assertIsNone(re.search(r"\{\{[a-z_]+\}\}", html))
        self.assertIn(SEO_TITLE, html)


if __name__ == "__main__":
    unittest.main()
