#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第八輪 UX：藍新 MPG 加解密與驗簽頁首屏、手機間距、圖示與對比。"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLPAGES = ROOT / "sitekit" / "toolpages.py"
TOOLKIT = ROOT / "sitekit" / "toolkit.py"
BUILD = ROOT / "build.py"
CSS = ROOT / "static" / "tools.css"
UI = ROOT / "static" / "tool-ui.js"
ICONS = ROOT / "sitekit" / "icons.py"
CORE = ROOT / "static" / "tool-core.js"
PUBLIC = ROOT / "public" / "tools" / "newebpay-mpg-crypto" / "index.html"
AI_LABEL = "本文由 AI 協助生成"
H1 = "藍新 MPG 加解密與驗簽"
OLD_H1 = "藍新金流 MPG TradeInfo 加解密與 TradeSha 驗簽工具"
PRIVACY = "僅於本機運算，不上傳資料"
INTRO = "在瀏覽器本機加解密 TradeInfo，並計算與驗證 TradeSha。"
PROD_WARN = "請勿輸入正式環境金鑰或真實客戶資料"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _np_src() -> str:
    src = _read(TOOLPAGES)
    match = re.search(r"def newebmpg_widget\(\):[\s\S]*?\n\ndef ", src)
    if not match:
        raise AssertionError("newebmpg_widget() not found")
    return match.group(0)


def _np_html() -> str:
    import sys

    sys.path.insert(0, str(ROOT))
    from sitekit.toolpages import newebmpg_widget

    return newebmpg_widget()


def _page_html() -> str:
    import sys

    sys.path.insert(0, str(ROOT))
    from sitekit.toolkit import tool_layout
    from sitekit.toolpages import newebmpg_widget
    from sitekit import tooldocs

    crumbs = (
        '<li><a href="/">首頁</a></li><li><a href="/tools/">開發者工具</a></li>'
        '<li><a href="/tools/newebpay-mpg-crypto/" aria-current="page">藍新 MPG 加解密驗簽</a></li>'
    )
    return tool_layout(
        crumbs,
        H1,
        INTRO,
        [],
        newebmpg_widget(),
        tooldocs.newebmpg_docs(),
        "",
        compact=True,
        page_class="tk-np-page",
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


def _r8(css: str) -> str:
    marker = "/* R8 newebpay"
    idx = css.find(marker)
    if idx < 0:
        raise AssertionError("missing R8 newebpay CSS block")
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


def _svg_size(html: str, needle: str) -> tuple[float, float]:
    idx = html.find(needle)
    if idx < 0:
        raise AssertionError("missing markup: %s" % needle)
    window = html[max(0, idx - 500) : idx + 500]
    svg = re.search(r"<svg\b[^>]*>", window)
    if not svg:
        raise AssertionError("missing SVG near %s" % needle)
    tag = svg.group(0)
    width = re.search(r'\bwidth="([0-9.]+)"', tag)
    height = re.search(r'\bheight="([0-9.]+)"', tag)
    if not width or not height:
        raise AssertionError("SVG near %s missing width/height" % needle)
    return float(width.group(1)), float(height.group(1))


class MpgHeroSourceTests(unittest.TestCase):
    def test_compact_heading_intro_privacy_and_collapsed_details(self):
        html = _page_html()
        self.assertIn("<h1>%s</h1>" % H1, html)
        self.assertNotIn(OLD_H1, html)
        header = re.search(r'<header class="tk-hd">.*?</header>', html, flags=re.S)
        self.assertIsNotNone(header)
        self.assertIn(INTRO, header.group(0))
        self.assertIn('class="tk-lead"', header.group(0))
        self.assertNotIn('class="chip"', header.group(0))
        self.assertNotIn("tk-chips", header.group(0))
        self.assertEqual(header.group(0).count("<p"), 1)
        self.assertIn(PRIVACY, html)
        self.assertNotIn("資料隱私", html)
        self.assertNotIn("本工具供 API 開發與測試使用", html.split("<details", 1)[0])
        privacy = re.search(r'class="[^"]*np-privacy[^"]*"[\s\S]*?</aside>', html)
        self.assertIsNotNone(privacy)
        block = privacy.group(0)
        self.assertIn("<svg", block)
        self.assertIn("shield", _read(ICONS))
        self.assertIn('aria-hidden="true"', block)
        self.assertRegex(block, r'width="20"')
        self.assertRegex(block, r'height="20"')
        self.assertIn("<details", block)
        self.assertNotRegex(block, r"<details[^>]*\sopen")
        self.assertRegex(block, r"<summary[^>]*>[\s\S]*僅於本機運算，不上傳資料")
        self.assertIn("不會上傳", block)
        self.assertIn("np-privacy-chevron", block)
        self.assertIn("tk-np-page", html)
        self.assertIn('id="np-key"', html)

    def test_production_key_warning_stays_visible_outside_details(self):
        html = _page_html()
        before_details = html.split("<details", 1)[0]
        self.assertIn(PROD_WARN, before_details)
        privacy = re.search(r'class="[^"]*np-privacy[^"]*"[\s\S]*?</aside>', html)
        self.assertIsNotNone(privacy)
        visible = privacy.group(0).split("<details", 1)[0]
        self.assertIn(PROD_WARN, visible)

    def test_build_uses_compact_mpg_layout(self):
        src = _read(BUILD)
        self.assertIn(H1, src)
        self.assertIn(INTRO, src)
        self.assertIn("tk-np-page", src)
        self.assertRegex(src, r'w == "newebmpg"[\s\S]{0,280}compact=True')


class MpgLayoutSourceTests(unittest.TestCase):
    def test_inputs_and_crypto_ids_stay(self):
        html = _np_html()
        self.assertIn('id="np-key"', html)
        self.assertIn('id="np-iv"', html)
        self.assertIn('id="np-hex"', html)
        self.assertIn('id="np-info"', html)
        self.assertIn("加密並計算 TradeSha", html)
        self.assertIn("newebMpgEncrypt", _read(CORE))
        self.assertIn("newebMpgDecryptVerify", _read(CORE))

    def test_action_icons_are_20px_inline_svg(self):
        html = _np_html()
        reveal = re.search(r'<button[^>]*data-reveal="np-key"[\s\S]*?</button>', html)
        copy = re.search(r'<button[^>]*data-copy="np-info"[\s\S]*?</button>', html)
        run = re.search(r'<button[^>]*data-run[\s\S]*?</button>', html)
        self.assertIsNotNone(reveal)
        self.assertIsNotNone(copy)
        self.assertIsNotNone(run)
        self.assertIn("<svg", reveal.group(0))
        self.assertIn("<svg", copy.group(0))
        self.assertIn("<svg", run.group(0))
        self.assertIn('data-run-icon="enc"', run.group(0))
        self.assertIn('data-run-icon="dec"', run.group(0))
        for needle in (
            'data-reveal="np-key"',
            'data-copy="np-info"',
            'data-run-icon="enc"',
            'data-run-icon="dec"',
        ):
            width, height = _svg_size(html, needle)
            self.assertEqual(width, 20)
            self.assertEqual(height, 20)
        self.assertIn("eye", _read(ICONS))
        self.assertIn("copy", _read(ICONS))
        src = _np_src()
        self.assertNotIn("Encrypt", src)
        self.assertNotIn("Decrypt", src)
        self.assertNotIn("Show password", src)


class MpgCssTests(unittest.TestCase):
    def test_mobile_padding_wrap_and_desktop_two_columns(self):
        r8 = _r8(_read(CSS))
        self.assertRegex(
            r8,
            r"@media \(min-width:960px\)[\s\S]*\[data-tool=newebmpg\][^{]*\.tk-grid\{[^}]*grid-template-columns:\s*minmax\(0,\s*1fr\)\s+minmax\(0,\s*1fr\)",
        )
        self.assertRegex(
            r8,
            r"@media \(max-width:959px\)[\s\S]*\[data-tool=newebmpg\][^{]*\.tk-grid\{[^}]*grid-template-columns:\s*minmax\(0,\s*1fr\)",
        )
        mobile = r8[r8.find("@media (max-width:640px)") :]
        self.assertRegex(mobile, r"\.tk-np-page\{[^}]*padding-left:\s*16px")
        self.assertRegex(mobile, r"\.tk-np-page\{[^}]*padding-right:\s*16px")
        self.assertRegex(mobile, r"\.tk-np-page[^{]*\.tk-panel\{[^}]*padding:\s*16px")
        self.assertRegex(r8, r"\.tk-np-page[^{]*\{[^}]*max-width:\s*100%")
        self.assertRegex(r8, r"\[data-tool=newebmpg\]\{[^}]*min-width:\s*0")
        self.assertRegex(r8, r"\[data-tool=newebmpg\][^{]*\.tk-val\{[^}]*overflow-wrap:\s*anywhere")
        self.assertRegex(r8, r"\[data-tool=newebmpg\][^{]*\.tk-val\{[^}]*min-width:\s*0")
        self.assertRegex(r8, r"@media \(max-width:390px\)")

    def test_controls_are_44px_and_icons_are_20px(self):
        r8 = _r8(_read(CSS))
        self.assertGreaterEqual(_px(_css_decl(r8, "[data-tool=newebmpg] .tk-input", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r8, "[data-tool=newebmpg] .tk-btn", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r8, "[data-tool=newebmpg] .btn", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r8, "[data-tool=newebmpg] .tk-tabs [role=tab]", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r8, "[data-tool=newebmpg] .tk-seg-o span", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r8, "[data-tool=newebmpg] .tk-reveal", "min-height")), 44)
        icon = _css_decl(r8, "[data-tool=newebmpg] .ic", "width")
        self.assertEqual(_px(icon), 20)
        self.assertEqual(_css_decl(r8, "[data-tool=newebmpg] .ic", "height"), icon)

    def test_privacy_summary_has_visible_expand_chevron(self):
        r8 = _r8(_read(CSS))
        summary = _css_rules(r8, ".np-privacy-more summary")
        self.assertTrue(summary)
        uses_flex = any("display:flex" in block.replace(" ", "") for block in summary)
        html = _np_html()
        if uses_flex:
            self.assertIn("np-privacy-chevron", html)
            self.assertRegex(r8, r"\.np-privacy-chevron\{[^}]*width:\s*[0-9.]+px")
            self.assertRegex(r8, r"\.np-privacy-more\[open\][^{]*\.np-privacy-chevron\{[^}]*transform:\s*rotate")

    def test_contrast_tokens_meet_aa_in_light_and_dark(self):
        r8 = _r8(_read(CSS))
        self.assertIn("#0F766E", r8)
        self.assertIn("#475569", r8)
        self.assertIn("#5EEAD4", r8)
        self.assertIn("#CBD5E1", r8)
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
        self.assertGreaterEqual(_contrast_ratio(_css_color("#FFFFFF"), _css_color("#0F766E")), 4.5)

    def test_no_ai_disclaimer_in_changed_sources(self):
        for path in (TOOLPAGES, TOOLKIT, BUILD, CSS, UI, ICONS):
            text = _read(path)
            self.assertNotIn(AI_LABEL, text, path.name)
            self.assertNotIn("AI 協助", text, path.name)
            self.assertNotIn("AI 生成", text, path.name)


class MpgUiPreserveIconTests(unittest.TestCase):
    def test_reveal_copy_and_mode_keep_inline_svg_labels(self):
        ui = _read(UI)
        self.assertIn("data-reveal-label", ui)
        self.assertIn("data-btn-label", ui)
        self.assertIn('data-run-icon="enc"', _np_html())
        self.assertIn("data-run-icon=dec", ui)
        self.assertIn("newebMpgEncrypt", _read(CORE))

    def test_reveal_accessible_name_matches_visible_hide_label(self):
        html = _np_html()
        reveal = re.search(r'<button[^>]*data-reveal="np-key"[^>]*>', html)
        self.assertIsNotNone(reveal)
        tag = reveal.group(0)
        self.assertIn('aria-label="顯示 HashKey"', tag)
        ui = _read(UI)
        setup = re.search(r"function setupKeys\([\s\S]*?\n  function maskKeys", ui)
        reset = re.search(r"function maskKeys\([\s\S]*?\n  function refreshMeters", ui)
        self.assertIsNotNone(setup)
        self.assertIsNotNone(reset)
        helper = re.search(r"function syncRevealName\([\s\S]*?\n  function setupKeys", ui)
        self.assertIsNotNone(helper)
        self.assertIn('setAttribute("aria-label"', helper.group(0))
        self.assertIn("隱藏", helper.group(0))
        self.assertIn("顯示", helper.group(0))
        self.assertIn("syncRevealName", setup.group(0))
        self.assertIn("syncRevealName", reset.group(0))

    def test_reset_clears_decrypted_parameter_rows(self):
        ui = _read(UI)
        reset_output = re.search(r"function resetOutput\([\s\S]*?\n  function resetAll", ui)
        init = re.search(r"function initNewebMpg\([\s\S]*?\n  function initToolsHub", ui)
        self.assertIsNotNone(reset_output)
        self.assertIsNotNone(init)
        self.assertIn("data-dec-rows", reset_output.group(0))
        self.assertIn("resetAll(tool)", init.group(0))
        self.assertIn("data-dec-rows", init.group(0))


class BuiltMpgPageTests(unittest.TestCase):
    def test_built_page_has_compact_hero_and_zero_ai_label(self):
        if not PUBLIC.is_file():
            self.skipTest("尚未產生 public/tools/newebpay-mpg-crypto/index.html")
        html = _read(PUBLIC)
        self.assertIn("<h1>%s</h1>" % H1, html)
        header = re.search(r'<header class="tk-hd">.*?</header>', html, flags=re.S)
        self.assertIsNotNone(header)
        self.assertNotIn(OLD_H1, header.group(0))
        self.assertIn(INTRO, header.group(0))
        self.assertNotIn("tk-chips", header.group(0))
        self.assertIn(PRIVACY, html)
        self.assertNotIn(AI_LABEL, html)
        self.assertNotIn("AI 協助", html)
        self.assertNotIn("AI 生成", html)
        self.assertIn('lang="zh-Hant-TW"', html)
        self.assertIn("np-privacy", html)
        self.assertIn(PROD_WARN, html.split("<details", 1)[0])
        self.assertIsNone(re.search(r"\{\{[a-z_]+\}\}", html))


if __name__ == "__main__":
    unittest.main()
