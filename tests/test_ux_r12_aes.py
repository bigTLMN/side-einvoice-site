#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第十二輪 UX：綠界電子發票 AES 工具手機首屏、精簡說明與觸控尺寸。"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLPAGES = ROOT / "sitekit" / "toolpages.py"
TOOLKIT = ROOT / "sitekit" / "toolkit.py"
BUILD = ROOT / "build.py"
CSS = ROOT / "static" / "tools.css"
UI = ROOT / "static" / "tool-ui.js"
CORE = ROOT / "static" / "tool-core.js"
ICONS = ROOT / "sitekit" / "icons.py"
SITE = ROOT / "site.json"
PUBLIC = ROOT / "public" / "tools" / "ecpay-invoice-aes" / "index.html"
AI_LABEL = "本文由 AI 協助生成"
H1 = "綠界電子發票 AES 加解密工具"
OLD_LEAD = "依綠界 B2C 電子發票 Data 封包規格，在瀏覽器本機做 AES-128-CBC 加密與解密，支援百分比編碼大小寫選項。"
LEAD = "在瀏覽器本機加密或解密綠界電子發票 Data。"
PRIVACY = "僅在本機運算，不上傳資料"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _aes_html() -> str:
    import sys

    sys.path.insert(0, str(ROOT))
    from sitekit.toolpages import aes_widget

    return aes_widget()


def _page_html() -> str:
    import sys

    sys.path.insert(0, str(ROOT))
    from sitekit.toolkit import tool_layout
    from sitekit.toolpages import aes_widget
    from sitekit import tooldocs

    crumbs = (
        '<li><a href="/">首頁</a></li><li><a href="/tools/">開發者工具</a></li>'
        '<li><a href="/tools/ecpay-invoice-aes/" aria-current="page">電子發票 AES 工具</a></li>'
    )
    return tool_layout(
        crumbs,
        H1,
        LEAD,
        [],
        aes_widget(),
        tooldocs.aes_docs(),
        "",
        compact=True,
        page_class="tk-aes-page",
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


def _r12(css: str) -> str:
    marker = "/* R12 aes"
    idx = css.find(marker)
    if idx < 0:
        raise AssertionError("missing R12 aes CSS block")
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


class AesHeroSourceTests(unittest.TestCase):
    def test_one_sentence_lead_and_compact_privacy_before_inputs(self):
        html = _page_html()
        self.assertIn("<h1>%s</h1>" % H1, html)
        header = re.search(r'<header class="tk-hd">.*?</header>', html, flags=re.S)
        self.assertIsNotNone(header)
        self.assertIn(LEAD, header.group(0))
        self.assertIn('class="tk-lead"', header.group(0))
        self.assertEqual(header.group(0).count("<p"), 1)
        self.assertNotIn(OLD_LEAD, html)
        self.assertNotIn("tk-chips", header.group(0))
        self.assertNotIn("資料隱私", html)
        self.assertNotIn("本工具供 API 開發與測試使用", html.split("<details", 1)[0])
        privacy = re.search(r'class="[^"]*aes-privacy[^"]*"[\s\S]*?</aside>', html)
        self.assertIsNotNone(privacy)
        block = privacy.group(0)
        self.assertIn("<svg", block)
        self.assertIn("shield", _read(ICONS))
        self.assertIn('aria-hidden="true"', block)
        self.assertRegex(block, r'width="20"')
        self.assertRegex(block, r'height="20"')
        self.assertIn("<details", block)
        self.assertNotRegex(block, r"<details[^>]*\sopen")
        self.assertRegex(block, r"<summary[^>]*>[\s\S]*僅在本機運算，不上傳資料")
        self.assertIn("瀏覽器", block)
        self.assertIn("不會上傳", block)
        self.assertIn("aes-privacy-chevron", block)
        self.assertIn("tk-aes-page", html)
        form_at = html.find('id="aes-key"')
        privacy_at = html.find("aes-privacy")
        self.assertGreater(form_at, 0)
        self.assertGreater(privacy_at, 0)
        self.assertLess(privacy_at, form_at)
        self.assertLess(html.find(LEAD), form_at)

    def test_build_uses_compact_aes_layout_and_keeps_crypto_ids(self):
        src = _read(BUILD)
        self.assertIn(H1, src)
        self.assertIn(LEAD, src)
        self.assertIn("tk-aes-page", src)
        self.assertRegex(src, r'w == "aes"[\s\S]{0,280}compact=True')
        html = _aes_html()
        for needle in ('id="aes-key"', 'id="aes-iv"', 'id="aes-plain"', 'id="aes-data"', 'name="aes-mode"', 'name="aes-case"'):
            self.assertIn(needle, html)
        self.assertIn("aesEncrypt", _read(CORE))
        self.assertIn("aesDecrypt", _read(CORE))
        self.assertIn("C.aesEncrypt", _read(UI))
        self.assertIn("C.aesDecrypt", _read(UI))


class AesCssAndAssetTests(unittest.TestCase):
    def test_mobile_390_touch_targets_and_contrast(self):
        r12 = _r12(_read(CSS))
        self.assertRegex(r12, r"@media \(max-width:390px\)")
        self.assertRegex(
            r12,
            r"@media \(max-width:959px\)[\s\S]*\[data-tool=aes\][^{]*\.tk-grid\{[^}]*grid-template-columns:\s*minmax\(0,\s*1fr\)",
        )
        mobile = r12[r12.find("@media (max-width:640px)") :]
        self.assertRegex(mobile, r"\.tk-aes-page\{[^}]*padding-left:\s*16px")
        self.assertRegex(mobile, r"\.tk-aes-page\{[^}]*padding-right:\s*16px")
        self.assertGreaterEqual(_px(_css_decl(r12, "[data-tool=aes] .tk-input", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r12, "[data-tool=aes] .tk-btn", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r12, "[data-tool=aes] .btn", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r12, "[data-tool=aes] .tk-seg-o span", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r12, "[data-tool=aes] .tk-reveal", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r12, ".aes-privacy-more summary", "min-height")), 44)
        self.assertIn("#0F766E", r12)
        self.assertIn("#475569", r12)
        self.assertIn("#5EEAD4", r12)
        self.assertIn("#CBD5E1", r12)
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

    def test_reveal_and_run_use_inline_svg_and_asset_version_bumped(self):
        html = _aes_html()
        reveal = re.search(r'<button[^>]*data-reveal="aes-key"[\s\S]*?</button>', html)
        run = re.search(r'<button[^>]*data-run[\s\S]*?</button>', html)
        self.assertIsNotNone(reveal)
        self.assertIsNotNone(run)
        self.assertIn("<svg", reveal.group(0))
        self.assertIn("<svg", run.group(0))
        self.assertIn("data-reveal-label", reveal.group(0))
        site = json.loads(_read(SITE))
        self.assertNotEqual(str(site.get("asset_version", "1")), "39")

    def test_no_ai_disclaimer_and_traditional_chinese_page(self):
        for path in (TOOLPAGES, TOOLKIT, BUILD, CSS, UI, ICONS):
            text = _read(path)
            self.assertNotIn(AI_LABEL, text, path.name)
            self.assertNotIn("AI 協助", text, path.name)
            self.assertNotIn("AI 生成", text, path.name)
        if PUBLIC.is_file():
            html = _read(PUBLIC)
            self.assertIn("<h1>%s</h1>" % H1, html)
            header = re.search(r'<header class="tk-hd">.*?</header>', html, flags=re.S)
            self.assertIsNotNone(header)
            self.assertIn(LEAD, header.group(0))
            self.assertNotIn(OLD_LEAD, header.group(0))
            self.assertIn(PRIVACY, html)
            self.assertNotIn(AI_LABEL, html)
            self.assertIn('lang="zh-Hant-TW"', html)
            self.assertIn("aes-privacy", html)
            self.assertIsNone(re.search(r"\{\{[a-z_]+\}\}", html))


if __name__ == "__main__":
    unittest.main()
