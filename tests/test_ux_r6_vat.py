#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第六輪 UX：台灣 5% 營業稅試算頁首屏、操作列與結果層級。"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLPAGES = ROOT / "sitekit" / "toolpages.py"
TOOLKIT = ROOT / "sitekit" / "toolkit.py"
BUILD = ROOT / "build.py"
CSS = ROOT / "static" / "tools.css"
STYLE = ROOT / "static" / "style.css"
UI = ROOT / "static" / "tool-ui.js"
PUBLIC = ROOT / "public" / "tools" / "taiwan-vat-calculator" / "index.html"
AI_LABEL = "本文由 AI 協助生成"
H1 = "台灣 5% 營業稅試算"
OLD_H1 = "台灣 5% 營業稅含稅／未稅／折讓稅額試算器"
PRIVACY = "僅在本機計算"
TABS = ("含稅換算", "折讓試算", "多品項")
OLD_TABS = ("含稅／未稅換算", "折讓稅額試算", "多品項與整單折扣")


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _vat_src() -> str:
    src = _read(TOOLPAGES)
    match = re.search(r"def vat_widget\(\):[\s\S]*?\n\ndef |\ndef vat_widget\(\):[\s\S]*\Z", src)
    if not match:
        raise AssertionError("vat_widget() not found")
    return match.group(0)


def _vat_html() -> str:
    import sys

    sys.path.insert(0, str(ROOT))
    from sitekit.toolpages import vat_widget

    return vat_widget()


def _page_html() -> str:
    import sys

    sys.path.insert(0, str(ROOT))
    from sitekit.toolkit import tool_layout
    from sitekit.toolpages import vat_widget
    from sitekit import tooldocs

    crumbs = (
        '<li><a href="/">首頁</a></li><li><a href="/tools/">開發者工具</a></li>'
        '<li><a href="/tools/taiwan-vat-calculator/" aria-current="page">5% 營業稅試算器</a></li>'
    )
    return tool_layout(
        crumbs,
        H1,
        "",
        [],
        vat_widget(),
        tooldocs.vat_docs(),
        "",
        compact=True,
        page_class="tk-vat-page",
    )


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


def _r6(css: str) -> str:
    marker = "/* R6 vat"
    idx = css.find(marker)
    if idx < 0:
        raise AssertionError("missing R6 vat CSS block")
    return css[idx:]


def _css_color(value: str) -> tuple[float, float, float, float]:
    value = value.strip()
    hex_match = re.fullmatch(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})", value)
    if hex_match:
        raw = hex_match.group(1)
        if len(raw) == 3:
            raw = "".join(ch * 2 for ch in raw)
        rgb = tuple(int(raw[i : i + 2], 16) for i in (0, 2, 4))
        return (float(rgb[0]), float(rgb[1]), float(rgb[2]), 1.0)
    raise AssertionError("unsupported CSS color: %s" % value)


def _channel(value: float) -> float:
    scaled = value / 255.0
    if scaled <= 0.04045:
        return scaled / 12.92
    return ((scaled + 0.055) / 1.055) ** 2.4


def _luminance(color: tuple[float, float, float, float]) -> float:
    red, green, blue, _alpha = color
    return 0.2126 * _channel(red) + 0.7152 * _channel(green) + 0.0722 * _channel(blue)


def _contrast_ratio(
    fg: tuple[float, float, float, float], bg: tuple[float, float, float, float]
) -> float:
    lighter = max(_luminance(fg), _luminance(bg))
    darker = min(_luminance(fg), _luminance(bg))
    return (lighter + 0.05) / (darker + 0.05)


def _px(value: str) -> float:
    match = re.search(r"([0-9.]+)px", value)
    if not match:
        raise AssertionError("expected px value, got %s" % value)
    return float(match.group(1))


class VatHeroSourceTests(unittest.TestCase):
    def test_compact_heading_privacy_and_no_long_intro(self):
        html = _page_html()
        self.assertIn("<h1>%s</h1>" % H1, html)
        self.assertNotIn(OLD_H1, html)
        header = re.search(r'<header class="tk-hd">.*?</header>', html, flags=re.S)
        self.assertIsNotNone(header)
        self.assertNotIn('class="tk-lead"', header.group(0))
        self.assertNotIn('class="chip"', header.group(0))
        self.assertNotIn("tk-chips", header.group(0))
        self.assertIn(PRIVACY, html)
        self.assertNotIn("資料隱私", html)
        self.assertNotIn("本工具供 API 開發與測試使用", html)
        privacy = re.search(r'class="[^"]*vat-privacy[^"]*"[\s\S]*?</(?:p|aside|div)>', html)
        self.assertIsNotNone(privacy)
        block = privacy.group(0)
        self.assertIn("<svg", block)
        self.assertIn('aria-hidden="true"', block)
        self.assertRegex(block, r'width="18"')
        self.assertRegex(block, r'height="18"')
        self.assertIn("tk-vat-page", html)

    def test_amount_and_calculate_precede_samples(self):
        html = _vat_html()
        amount_at = html.find('id="vat-amount"')
        run_at = html.find("data-run")
        sample_at = html.find("data-single-sample")
        self.assertGreater(amount_at, 0)
        self.assertGreater(run_at, amount_at)
        self.assertGreater(sample_at, run_at)


class VatControlSourceTests(unittest.TestCase):
    def test_short_tabs_decimal_inputs_and_two_direction_options(self):
        html = _vat_html()
        src = _vat_src()
        for label in TABS:
            self.assertIn(">%s</button>" % label, html)
        for label in OLD_TABS:
            self.assertNotIn(label, html)
        self.assertEqual(html.count('role="tab"'), 3)
        self.assertIn('inputmode="decimal"', html)
        self.assertRegex(html, r'id="vat-amount"[^>]*inputmode="decimal"|inputmode="decimal"[^>]*id="vat-amount"')
        self.assertIn("未稅 → 含稅", html)
        self.assertIn("含稅 → 未稅", html)
        self.assertIn('name="vat-single-mode"', html)
        self.assertNotIn("Calculate", src)
        self.assertNotIn("Amount", src)

    def test_result_hierarchy_highlights_taxed_total_and_collapses_notes(self):
        html = _vat_html()
        self.assertIn('id="vat-g"', html)
        self.assertIn('id="vat-u"', html)
        self.assertIn('id="vat-t"', html)
        taxed = re.search(r'<[^>]*class="[^"]*vat-kpi-taxed[^"]*"[\s\S]*?id="vat-g"', html)
        self.assertIsNotNone(taxed)
        self.assertIn("含稅金額", html)
        self.assertIn("未稅金額", html)
        self.assertRegex(html, r"<details[^>]*class=\"[^\"]*vat-notes")
        details = re.search(r"<details[^>]*vat-notes[\s\S]*?</details>", html)
        self.assertIsNotNone(details)
        self.assertIn("四捨五入", details.group(0))
        self.assertIn("申報", details.group(0))
        self.assertNotIn('class="tk-disclaimer"', html)
        self.assertIn("vat-kpis", html)


class VatCssTests(unittest.TestCase):
    def test_mobile_tabs_are_equal_three_columns_without_wrap(self):
        r6 = _r6(_read(CSS))
        self.assertRegex(
            r6,
            r"\[data-tool=vat\][^{]*\.tk-tabs\{[^}]*grid-template-columns:\s*repeat\(3,\s*minmax\(0,\s*1fr\)\)",
        )
        self.assertRegex(r6, r"\[data-tool=vat\][^{]*\.tk-tabs\{[^}]*flex-wrap:\s*nowrap")
        mobile = r6[r6.find("@media (max-width:640px)") :] if "@media (max-width:640px)" in r6 else r6
        self.assertNotRegex(mobile, r"\[data-tool=vat\][^{]*\.tk-tabs\{[^}]*flex-wrap:\s*wrap")

    def test_direction_toggle_is_two_columns_and_taps_are_44px(self):
        r6 = _r6(_read(CSS))
        self.assertRegex(
            r6,
            r"\[data-tool=vat\][^{]*\.tk-seg\{[^}]*grid-template-columns:\s*(?:repeat\(2,\s*minmax\(0,\s*1fr\)\)|minmax\(0,\s*1fr\)\s+minmax\(0,\s*1fr\))",
        )
        self.assertGreaterEqual(_px(_css_decl(r6, "[data-tool=vat] .tk-tabs [role=tab]", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r6, "[data-tool=vat] .tk-seg-o span", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r6, "[data-tool=vat] .tk-input", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r6, "[data-tool=vat] .tk-btn", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r6, "[data-tool=vat] .btn", "min-height")), 44)

    def test_result_grid_desktop_two_col_mobile_one_col(self):
        r6 = _r6(_read(CSS))
        self.assertRegex(
            r6,
            r"@media \(min-width:1280px\)[\s\S]*\[data-tool=vat\][^{]*\.tk-grid\{[^}]*grid-template-columns:\s*minmax\(0,\s*1fr\)\s+minmax\(0,\s*1fr\)",
        )
        self.assertRegex(
            r6,
            r"@media \(max-width:390px\)[\s\S]*\[data-tool=vat\][^{]*\.tk-grid\{[^}]*grid-template-columns:\s*minmax\(0,\s*1fr\)",
        )
        self.assertRegex(r6, r"\.vat-kpi-taxed[^{]*\{[^}]*font-weight:\s*(?:[7-9]00|bold)")
        taxed_size = None
        for block in _css_rules(r6, ".vat-kpi-taxed .vat-kpi-n") + _css_rules(r6, ".vat-kpi-n"):
            if "font-size:" in block:
                taxed_size = _decl(block, "font-size")
                break
        self.assertIsNotNone(taxed_size)
        self.assertGreaterEqual(_px(taxed_size), 28)

    def test_mobile_padding_overflow_and_contrast(self):
        r6 = _r6(_read(CSS))
        mobile = r6[r6.find("@media (max-width:640px)") :]
        self.assertRegex(mobile, r"\.tk-vat-page\{[^}]*padding-left:\s*16px")
        self.assertRegex(mobile, r"\.tk-vat-page\{[^}]*padding-right:\s*16px")
        self.assertRegex(r6, r"\.tk-vat-page[^{]*\{[^}]*max-width:\s*100%")
        self.assertRegex(r6, r"\[data-tool=vat\]\{[^}]*max-width:\s*100%")
        self.assertNotRegex(r6, r"overflow-x:\s*scroll")
        self.assertIn("#0F766E", r6)
        self.assertIn("#475569", r6)
        light_primary = _css_color("#0F766E")
        light_secondary = _css_color("#475569")
        white = _css_color("#FFFFFF")
        bg = _css_color("#F8FAFC")
        self.assertGreaterEqual(_contrast_ratio(light_primary, white), 4.5)
        self.assertGreaterEqual(_contrast_ratio(light_secondary, white), 4.5)
        self.assertGreaterEqual(_contrast_ratio(light_primary, bg), 4.5)
        self.assertGreaterEqual(_contrast_ratio(_css_color("#FFFFFF"), light_primary), 4.5)
        dark_primary = _css_color("#5EEAD4")
        dark_secondary = _css_color("#CBD5E1")
        dark_bg = _css_color("#101A2B")
        self.assertGreaterEqual(_contrast_ratio(dark_primary, dark_bg), 4.5)
        self.assertGreaterEqual(_contrast_ratio(dark_secondary, dark_bg), 4.5)
        self.assertIn("#5EEAD4", r6)
        self.assertIn("#CBD5E1", r6)
        self.assertRegex(r6, r"\.vat-privacy[^{]*svg|\.vat-privacy \.ic\{[^}]*width:\s*18px")
        self.assertRegex(r6, r"\[data-tool=vat\][^{]*svg|\.ic\{[^}]*width:\s*20px")

    def test_no_ai_disclaimer_in_changed_sources(self):
        for path in (TOOLPAGES, TOOLKIT, BUILD, CSS, UI):
            text = _read(path)
            self.assertNotIn(AI_LABEL, text, path.name)
            self.assertNotIn("AI 協助", text, path.name)
            self.assertNotIn("AI 生成", text, path.name)


class BuiltVatPageTests(unittest.TestCase):
    def test_built_page_has_compact_hero_and_zero_ai_label(self):
        if not PUBLIC.is_file():
            self.skipTest("尚未產生 public/tools/taiwan-vat-calculator/index.html")
        html = _read(PUBLIC)
        self.assertIn("<h1>%s</h1>" % H1, html)
        header = re.search(r'<header class="tk-hd">.*?</header>', html, flags=re.S)
        self.assertIsNotNone(header)
        self.assertNotIn(OLD_H1, header.group(0))
        self.assertNotIn('class="tk-lead"', header.group(0))
        self.assertNotIn("tk-chips", header.group(0))
        self.assertIn(PRIVACY, html)
        for label in TABS:
            self.assertIn(label, html)
        self.assertNotIn(AI_LABEL, html)
        self.assertNotIn("AI 協助", html)
        self.assertNotIn("AI 生成", html)
        self.assertIn('lang="zh-Hant-TW"', html)
        self.assertIn('inputmode="decimal"', html)
        self.assertIn("vat-notes", html)
        self.assertIsNone(re.search(r"\{\{[a-z_]+\}\}", html))


if __name__ == "__main__":
    unittest.main()
