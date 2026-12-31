#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第七輪 UX：綠界 CheckMacValue 計算器首屏、單欄操作與對比。"""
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
PUBLIC = ROOT / "public" / "tools" / "ecpay-checkmacvalue" / "index.html"
AI_LABEL = "本文由 AI 協助生成"
H1 = "綠界檢查碼計算器"
OLD_H1 = "綠界金流 CheckMacValue 計算器"
PRIVACY = "僅在本機運算，不上傳資料"
OLD_EMPTY = "輸入金鑰與交易參數後按「計算」，CheckMacValue 與每一步的中間結果會顯示在這裡。"
SHORT_EMPTY = "計算後，檢查碼會顯示在這裡。"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _cmv_src() -> str:
    src = _read(TOOLPAGES)
    match = re.search(r"def cmv_widget\(\):[\s\S]*?\n\ndef ", src)
    if not match:
        raise AssertionError("cmv_widget() not found")
    return match.group(0)


def _cmv_html() -> str:
    import sys

    sys.path.insert(0, str(ROOT))
    from sitekit.toolpages import cmv_widget

    return cmv_widget()


def _page_html() -> str:
    import sys

    sys.path.insert(0, str(ROOT))
    from sitekit.toolkit import tool_layout
    from sitekit.toolpages import cmv_widget
    from sitekit import tooldocs

    crumbs = (
        '<li><a href="/">首頁</a></li><li><a href="/tools/">開發者工具</a></li>'
        '<li><a href="/tools/ecpay-checkmacvalue/" aria-current="page">CheckMacValue 計算器</a></li>'
    )
    return tool_layout(
        crumbs,
        H1,
        "",
        [],
        cmv_widget(),
        tooldocs.cmv_docs(),
        "",
        compact=True,
        page_class="tk-cmv-page",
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


def _r7(css: str) -> str:
    marker = "/* R7 cmv"
    idx = css.find(marker)
    if idx < 0:
        raise AssertionError("missing R7 cmv CSS block")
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
    window = html[max(0, idx - 400) : idx + 400]
    svg = re.search(r"<svg\b[^>]*>", window)
    if not svg:
        raise AssertionError("missing SVG near %s" % needle)
    tag = svg.group(0)
    width = re.search(r'\bwidth="([0-9.]+)"', tag)
    height = re.search(r'\bheight="([0-9.]+)"', tag)
    if not width or not height:
        raise AssertionError("SVG near %s missing width/height" % needle)
    return float(width.group(1)), float(height.group(1))


class CmvHeroSourceTests(unittest.TestCase):
    def test_compact_heading_privacy_and_no_repeated_intro(self):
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
        self.assertNotIn("本工具供 API 開發與測試使用", html.split("<details", 1)[0])
        privacy = re.search(r'class="[^"]*cmv-privacy[^"]*"[\s\S]*?</aside>', html)
        self.assertIsNotNone(privacy)
        block = privacy.group(0)
        self.assertIn("<svg", block)
        self.assertIn('aria-hidden="true"', block)
        self.assertRegex(block, r'width="2[0-4]"')
        self.assertRegex(block, r'height="2[0-4]"')
        self.assertIn("<details", block)
        self.assertNotRegex(block, r"<details[^>]*\sopen")
        self.assertRegex(block, r"<summary[^>]*>[\s\S]*僅在本機運算，不上傳資料")
        self.assertIn("不會上傳", block)
        self.assertNotIn("所有計算都在這個分頁內以瀏覽器內建的 Web Crypto API 執行", block)
        self.assertIn("MD5", block)
        self.assertIn("JavaScript", block)
        self.assertIn("cmv-privacy-chevron", block)
        self.assertIn("tk-cmv-page", html)
        self.assertIn('id="cmv-key"', html)

    def test_build_uses_compact_cmv_layout(self):
        src = _read(BUILD)
        self.assertIn("綠界檢查碼計算器", src)
        self.assertIn("tk-cmv-page", src)
        self.assertRegex(src, r'w == "cmv"[\s\S]{0,240}compact=True')


class CmvLayoutSourceTests(unittest.TestCase):
    def test_empty_helper_is_short_and_inputs_stay(self):
        html = _cmv_html()
        self.assertIn(SHORT_EMPTY, html)
        self.assertNotIn(OLD_EMPTY, html)
        self.assertIn('id="cmv-json"', html)
        self.assertIn('id="cmv-supplied"', html)
        self.assertIn("計算 CheckMacValue", html)
        self.assertIn("驗證 CheckMacValue", _read(UI))

    def test_action_icons_are_inline_svg(self):
        html = _cmv_html()
        reveal = re.search(r'<button[^>]*data-reveal="cmv-key"[\s\S]*?</button>', html)
        copy = re.search(r'<button[^>]*data-copy="cmv-result"[\s\S]*?</button>', html)
        run = re.search(r'<button[^>]*data-run[\s\S]*?</button>', html)
        self.assertIsNotNone(reveal)
        self.assertIsNotNone(copy)
        self.assertIsNotNone(run)
        self.assertIn("<svg", reveal.group(0))
        self.assertIn("<svg", copy.group(0))
        self.assertIn("<svg", run.group(0))
        self.assertIn('data-run-icon="calc"', run.group(0))
        self.assertIn('data-run-icon="verify"', run.group(0))
        for needle in ('data-reveal="cmv-key"', 'data-copy="cmv-result"', "data-run"):
            width, height = _svg_size(html, needle)
            self.assertGreaterEqual(width, 20)
            self.assertLessEqual(width, 24)
            self.assertGreaterEqual(height, 20)
            self.assertLessEqual(height, 24)
        self.assertIn("eye", _read(ICONS))
        src = _cmv_src()
        self.assertNotIn("Calculate", src)
        self.assertNotIn("Verify", src)
        self.assertNotIn("Show password", src)


class CmvCssTests(unittest.TestCase):
    def test_mobile_single_column_desktop_two_and_16px_padding(self):
        r7 = _r7(_read(CSS))
        self.assertRegex(
            r7,
            r"@media \(min-width:960px\)[\s\S]*\[data-tool=cmv\][^{]*\.tk-grid\{[^}]*grid-template-columns:\s*minmax\(0,\s*1fr\)\s+minmax\(0,\s*1fr\)",
        )
        self.assertRegex(
            r7,
            r"@media \(max-width:959px\)[\s\S]*\[data-tool=cmv\][^{]*\.tk-grid\{[^}]*grid-template-columns:\s*minmax\(0,\s*1fr\)",
        )
        mobile = r7[r7.find("@media (max-width:640px)") :]
        self.assertRegex(mobile, r"\.tk-cmv-page\{[^}]*padding-left:\s*16px")
        self.assertRegex(mobile, r"\.tk-cmv-page\{[^}]*padding-right:\s*16px")
        self.assertRegex(r7, r"\.tk-cmv-page[^{]*\{[^}]*max-width:\s*100%")
        self.assertRegex(r7, r"\[data-tool=cmv\]\{[^}]*min-width:\s*0")
        self.assertRegex(r7, r"\[data-tool=cmv\][^{]*\.tk-val\{[^}]*overflow-wrap:\s*anywhere")
        self.assertRegex(r7, r"\[data-tool=cmv\][^{]*\.tk-val\{[^}]*min-width:\s*0")

    def test_controls_are_44px_and_icons_are_20_to_24px(self):
        r7 = _r7(_read(CSS))
        self.assertGreaterEqual(_px(_css_decl(r7, "[data-tool=cmv] .tk-input", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r7, "[data-tool=cmv] .tk-btn", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r7, "[data-tool=cmv] .btn", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r7, "[data-tool=cmv] .tk-tabs [role=tab]", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r7, "[data-tool=cmv] .tk-seg-o span", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r7, "[data-tool=cmv] .tk-reveal", "min-height")), 44)
        icon = _css_decl(r7, "[data-tool=cmv] .ic", "width")
        self.assertGreaterEqual(_px(icon), 20)
        self.assertLessEqual(_px(icon), 24)
        self.assertEqual(_css_decl(r7, "[data-tool=cmv] .ic", "height"), icon)

    def test_privacy_summary_has_visible_expand_chevron(self):
        r7 = _r7(_read(CSS))
        summary = _css_rules(r7, ".cmv-privacy-more summary")
        self.assertTrue(summary)
        uses_flex = any("display:flex" in block.replace(" ", "") for block in summary)
        html = _cmv_html()
        if uses_flex:
            self.assertIn("cmv-privacy-chevron", html)
            self.assertRegex(r7, r"\.cmv-privacy-chevron\{[^}]*width:\s*[0-9.]+px")
            self.assertRegex(r7, r"\.cmv-privacy-more\[open\][^{]*\.cmv-privacy-chevron\{[^}]*transform:\s*rotate")

    def test_contrast_tokens_meet_aa_in_light_and_dark(self):
        r7 = _r7(_read(CSS))
        self.assertIn("#0F766E", r7)
        self.assertIn("#475569", r7)
        self.assertIn("#5EEAD4", r7)
        self.assertIn("#CBD5E1", r7)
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


class CmvUiPreserveIconTests(unittest.TestCase):
    def test_reveal_and_copy_keep_inline_svg_labels(self):
        ui = _read(UI)
        self.assertIn("data-reveal-label", ui)
        self.assertIn("data-btn-label", ui)
        self.assertIn('data-run-icon="verify"', _cmv_html())
        self.assertIn("checkMacValue", _read(ROOT / "static" / "tool-core.js"))

    def test_reveal_toggle_keeps_stable_name_or_drops_aria_pressed(self):
        html = _cmv_html()
        reveal = re.search(r'<button[^>]*data-reveal="cmv-key"[^>]*>', html)
        self.assertIsNotNone(reveal)
        tag = reveal.group(0)
        ui = _read(UI)
        setup = re.search(r"function setupKeys\([\s\S]*?\n  function maskKeys", ui)
        reset = re.search(r"function maskKeys\([\s\S]*?\n  function refreshMeters", ui)
        self.assertIsNotNone(setup)
        self.assertIsNotNone(reset)
        mutates_name = (
            'setAttribute("aria-label"' in setup.group(0)
            or 'setAttribute("aria-label"' in reset.group(0)
            or "隱藏 HashKey" in ui
        )
        keeps_pressed = 'aria-pressed' in tag or 'setAttribute("aria-pressed"' in setup.group(0)
        if keeps_pressed:
            self.assertIn('aria-label="顯示 HashKey"', tag)
            self.assertFalse(mutates_name)
        else:
            self.assertNotIn("aria-pressed", tag)
        import sys

        sys.path.insert(0, str(ROOT))
        from sitekit.toolkit import key_input

        other = key_input("aes-key", "HashKey", "hint")
        self.assertIn('aria-pressed="false"', other)
        self.assertIn('aria-label="顯示 HashKey"', other)
        self.assertIn('data-reveal="aes-key"', other)


class BuiltCmvPageTests(unittest.TestCase):
    def test_built_page_has_compact_hero_and_zero_ai_label(self):
        if not PUBLIC.is_file():
            self.skipTest("尚未產生 public/tools/ecpay-checkmacvalue/index.html")
        html = _read(PUBLIC)
        self.assertIn("<h1>%s</h1>" % H1, html)
        header = re.search(r'<header class="tk-hd">.*?</header>', html, flags=re.S)
        self.assertIsNotNone(header)
        self.assertNotIn(OLD_H1, header.group(0))
        self.assertNotIn('class="tk-lead"', header.group(0))
        self.assertNotIn("tk-chips", header.group(0))
        self.assertIn(PRIVACY, html)
        self.assertIn(SHORT_EMPTY, html)
        self.assertNotIn(OLD_EMPTY, html)
        self.assertNotIn(AI_LABEL, html)
        self.assertNotIn("AI 協助", html)
        self.assertNotIn("AI 生成", html)
        self.assertIn('lang="zh-Hant-TW"', html)
        self.assertIn("cmv-privacy", html)
        self.assertIsNone(re.search(r"\{\{[a-z_]+\}\}", html))


if __name__ == "__main__":
    unittest.main()
