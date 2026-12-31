#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第十輪 UX：綠界 vs 藍新手續費比較頁手機首屏、標題與查詢日期。"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPARE = ROOT / "sitekit" / "gatewaycompare.py"
CSS = ROOT / "static" / "gateway-compare.css"
FEE_CSS = ROOT / "static" / "fee-calculator.css"
STYLE = ROOT / "static" / "style.css"
JS = ROOT / "static" / "gateway-compare.js"
PUBLIC = ROOT / "public" / "compare" / "ecpay-vs-newebpay" / "index.html"
AI_LABEL = "本文由 AI 協助生成"
H1 = "綠界 vs 藍新手續費比較試算"
OLD_H1 = "綠界 ECPay vs 藍新 NewebPay 金流手續費比較＋手續費試算"
SEO_TITLE = "綠界 ECPay vs 藍新 NewebPay 手續費比較與試算"
LEAD = "比較綠界與藍新公開手續費，輸入月交易額與筆數即可試算差額。"
OLD_LEAD = "整理綠界 ECPay 與藍新 NewebPay 官方公開的收款手續費"
OLD_NOTE = "以下費率皆於當日在兩家官方公開頁面核對"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _body() -> str:
    import sys

    sys.path.insert(0, str(ROOT))
    from sitekit.gatewaycompare import body

    return body()


def _hero(html: str) -> str:
    match = re.search(r'<section class="page-hero">([\s\S]*?)</section>', html)
    if not match:
        raise AssertionError("missing compare page hero")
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
    marker = "/* R10 compare"
    idx = css.find(marker)
    if idx < 0:
        raise AssertionError("missing R10 compare CSS block")
    return css[idx:]


def _px(value: str) -> float:
    match = re.search(r"([0-9.]+)px", value)
    if not match:
        raise AssertionError("expected px value, got %s" % value)
    return float(match.group(1))


class CompareHeroSourceTests(unittest.TestCase):
    def test_heading_is_shorter_and_keeps_compare_meaning(self):
        html = _body()
        src = _read(COMPARE)
        self.assertIn('H1 = "%s"' % H1, src)
        self.assertIn("<h1>%s</h1>" % H1, html)
        self.assertNotIn(OLD_H1, html)
        self.assertIn("綠界", H1)
        self.assertIn("藍新", H1)
        self.assertIn("手續費比較", H1)
        self.assertIn("試算", H1)
        self.assertLessEqual(len(H1), 16)
        self.assertIn('TITLE = "%s"' % SEO_TITLE, src)

    def test_hero_lead_is_concise_and_query_date_stays(self):
        html = _body()
        hero = _hero(html)
        lead = re.search(r'<p class="lead">([\s\S]*?)</p>', hero)
        self.assertIsNotNone(lead)
        self.assertEqual(lead.group(1), LEAD)
        self.assertNotIn(OLD_LEAD, hero)
        self.assertLessEqual(len(LEAD), 42)
        self.assertIn("費率查詢日期：", hero)
        self.assertIn("2026-12-28", hero)
        self.assertIn("費率依商店條件而異，以官方公告為準", hero)
        self.assertNotIn(OLD_NOTE, hero)
        self.assertIn('class="fc-disclaimer gw-baseline"', hero)
        note = re.search(r'<p class="fc-disclaimer gw-baseline">([\s\S]*?)</p>', hero)
        self.assertIsNotNone(note)
        visible = re.sub(r"<[^>]+>", "", note.group(1))
        self.assertLessEqual(len(visible), 48)

    def test_conclusion_and_fee_facts_stay(self):
        html = _body()
        self.assertIn("先看結論", html)
        self.assertGreater(html.find("先看結論"), html.find("費率查詢日期："))
        for text in (
            "稅別不同，不能直接比百分比。",
            "綠界信用卡另有每筆 1 元處理費（含稅）。",
            "2.75%",
            "2.8%",
            "31 元",
            "28 元",
            "信用卡訂單處理費",
            "依官方核定／專案報價",
            'id="gw-amount"',
            'id="gw-results"',
        ):
            self.assertIn(text, html, text)


class CompareCssTests(unittest.TestCase):
    def test_hero_spacing_is_tighter_so_conclusion_appears_sooner(self):
        r10 = _r10(_read(CSS))
        self.assertRegex(r10, r"\.pg-gateway-compare \.page-hero \.wrap\{[^}]*padding-top:\s*(1[6-9]|2[0-8])px")
        self.assertRegex(r10, r"\.pg-gateway-compare \.page-hero \.wrap\{[^}]*padding-bottom:\s*(1[2-9]|2[0-4])px")
        mobile = r10[r10.find("@media (max-width:640px)") :]
        self.assertRegex(mobile, r"\.pg-gateway-compare \.page-hero \.wrap\{[^}]*padding-top:\s*(1[0-6])px")
        self.assertRegex(mobile, r"\.pg-gateway-compare \.page-hero \.wrap\{[^}]*padding-bottom:\s*(1[0-8])px")
        self.assertRegex(mobile, r"\.pg-gateway-compare \.page-hero h1\{[^}]*font-size:\s*2[4-6]px")
        self.assertRegex(r10, r"\.pg-gateway-compare \.fc-page\{[^}]*padding-top:\s*(1[0-6]|[8-9])px")
        self.assertRegex(r10, r"@media \(max-width:390px\)")

    def test_date_note_is_compact(self):
        r10 = _r10(_read(CSS))
        self.assertRegex(r10, r"\.pg-gateway-compare \.gw-baseline\{[^}]*padding:\s*6px 10px")
        self.assertRegex(r10, r"\.pg-gateway-compare \.gw-baseline strong\{[^}]*white-space:\s*nowrap")
        self.assertLessEqual(_px(_css_decl(r10, ".pg-gateway-compare .gw-baseline", "font-size")), 14)

    def test_page_stays_within_viewport_and_does_not_change_other_pages(self):
        r10 = _r10(_read(CSS))
        self.assertRegex(r10, r"\.pg-gateway-compare \.page-hero,.pg-gateway-compare \.fc-page\{[^}]*max-width:\s*100%")
        self.assertNotRegex(r10, r"overflow-x:\s*scroll")
        self.assertNotIn(".pg-pricing-calculator", r10)
        self.assertNotIn("R10 compare", _read(STYLE))
        self.assertNotIn("R10 compare", _read(FEE_CSS))

    def test_no_ai_disclaimer_in_changed_sources(self):
        for path in (COMPARE, CSS, JS):
            text = _read(path)
            self.assertNotIn(AI_LABEL, text, path.name)
            self.assertNotIn("AI 協助", text, path.name)
            self.assertNotIn("AI 生成", text, path.name)


class BuiltComparePageTests(unittest.TestCase):
    def test_built_page_has_compact_hero_and_zero_ai_label(self):
        if not PUBLIC.is_file():
            self.skipTest("尚未產生 public/compare/ecpay-vs-newebpay/index.html")
        html = _read(PUBLIC)
        self.assertIn("<h1>%s</h1>" % H1, html)
        hero = _hero(html)
        self.assertNotIn(OLD_H1, hero)
        self.assertIn(LEAD, hero)
        self.assertIn("費率查詢日期：2026-12-28", hero)
        self.assertIn("先看結論", html)
        self.assertIn('id="gw-amount"', html)
        self.assertIn('id="gw-results"', html)
        self.assertIn('lang="zh-Hant-TW"', html)
        self.assertIn('class="pg-gateway-compare"', html)
        self.assertNotIn(AI_LABEL, html)
        self.assertNotIn("AI 協助", html)
        self.assertNotIn("AI 生成", html)
        self.assertIsNone(re.search(r"\{\{[a-z_]+\}\}", html))
        self.assertIn(SEO_TITLE, html)
        self.assertIn("2.75%", html)
        self.assertIn("2.8%", html)


if __name__ == "__main__":
    unittest.main()
