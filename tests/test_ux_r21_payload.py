#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第二十一輪 UX：電子發票 JSON Payload 產生器手機首屏、精簡說明與觸控尺寸。"""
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
PUBLIC = ROOT / "public" / "tools" / "einvoice-payload" / "index.html"
AI_LABEL = "本文由 AI 協助生成"
H1 = "電子發票開立／作廢／折讓 JSON Payload 產生器"
OLD_LEAD = "依綠界 B2C 電子發票規格，在瀏覽器本機組出開立、作廢、折讓的 Data JSON；可切換完整 Request 結構。不做 AES 加密，也不呼叫綠界。"
LEAD = "在瀏覽器本機組出綠界電子發票開立、作廢與折讓 JSON。"
PRIVACY = "僅在本機運算，不上傳資料"
CHIPS = ("Issue／作廢／折讓", "JSON Data", "本機運算")


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _payload_html() -> str:
    import sys

    sys.path.insert(0, str(ROOT))
    from sitekit.toolpages import invpayload_widget

    return invpayload_widget()


def _page_html() -> str:
    import sys

    sys.path.insert(0, str(ROOT))
    from sitekit.toolkit import tool_layout
    from sitekit.toolpages import invpayload_widget
    from sitekit import tooldocs

    crumbs = (
        '<li><a href="/">首頁</a></li><li><a href="/tools/">開發者工具</a></li>'
        '<li><a href="/tools/einvoice-payload/" aria-current="page">發票 JSON Payload</a></li>'
    )
    return tool_layout(
        crumbs,
        H1,
        LEAD,
        list(CHIPS),
        invpayload_widget(),
        tooldocs.invpayload_docs(),
        "",
        compact=True,
        page_class="tk-ip-page",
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


def _r21(css: str) -> str:
    marker = "/* R21 invpayload"
    idx = css.find(marker)
    if idx < 0:
        raise AssertionError("missing R21 invpayload CSS block")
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


class PayloadHeroSourceTests(unittest.TestCase):
    def test_one_sentence_lead_chips_and_compact_privacy_before_inputs(self):
        html = _page_html()
        self.assertIn("<h1>%s</h1>" % H1, html)
        header = re.search(r'<header class="tk-hd">.*?</header>', html, flags=re.S)
        self.assertIsNotNone(header)
        self.assertIn(LEAD, header.group(0))
        self.assertIn('class="tk-lead"', header.group(0))
        self.assertEqual(header.group(0).count("<p"), 1)
        self.assertNotIn(OLD_LEAD, html)
        self.assertIn("tk-chips", header.group(0))
        for chip in CHIPS:
            self.assertIn(chip, header.group(0))
        self.assertNotIn("資料隱私", html)
        self.assertNotIn("本工具供 API 開發與測試使用", html.split("<details", 1)[0])
        privacy = re.search(r'class="[^"]*ip-privacy[^"]*"[\s\S]*?</aside>', html)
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
        self.assertIn("只在瀏覽器組出 JSON，不做 AES，也不呼叫綠界主機。", block)
        self.assertIn("不會把輸入寫入 Cookie 或本機儲存。", block)
        self.assertIn("ip-privacy-chevron", block)
        self.assertIn("tk-ip-page", html)
        form_at = html.find('id="ip-mid"')
        privacy_at = html.find("ip-privacy")
        self.assertGreater(form_at, 0)
        self.assertGreater(privacy_at, 0)
        self.assertLess(privacy_at, form_at)
        self.assertLess(html.find(LEAD), form_at)

    def test_build_uses_compact_payload_layout_and_keeps_generation_ids(self):
        src = _read(BUILD)
        self.assertIn(H1, src)
        self.assertIn(LEAD, src)
        self.assertIn("tk-ip-page", src)
        self.assertRegex(src, r'w == "invpayload"[\s\S]{0,320}compact=True')
        html = _payload_html()
        for needle in (
            'id="ip-mid"',
            'id="ip-relate"',
            'id="ip-inv-no"',
            'id="ip-alw-no"',
            'id="ip-data-only"',
            'id="ip-json"',
            'data-copy="ip-json"',
            "data-ip-download",
            'data-ip-kind="issue"',
            'data-ip-kind="invalid"',
            'data-ip-kind="allowance"',
            'data-tool="invpayload"',
        ):
            self.assertIn(needle, html)
        self.assertIn("buildEinvoicePayload", _read(CORE))
        self.assertIn("C.buildEinvoicePayload", _read(UI))
        self.assertIn("function initInvPayload", _read(UI))
        site = json.loads(_read(SITE))
        tool = next(t for t in site["tools"] if t.get("slug") == "einvoice-payload")
        self.assertEqual(tool.get("chips"), list(CHIPS))


class PayloadCssAndAssetTests(unittest.TestCase):
    def test_mobile_390_touch_targets_and_contrast(self):
        r21 = _r21(_read(CSS))
        self.assertRegex(r21, r"@media \(max-width:390px\)")
        self.assertRegex(
            r21,
            r"@media \(max-width:959px\)[\s\S]*\[data-tool=invpayload\][^{]*\.tk-grid\{[^}]*grid-template-columns:\s*minmax\(0,\s*1fr\)",
        )
        mobile = r21[r21.find("@media (max-width:640px)") :]
        self.assertRegex(mobile, r"\.tk-ip-page\{[^}]*padding-left:\s*16px")
        self.assertRegex(mobile, r"\.tk-ip-page\{[^}]*padding-right:\s*16px")
        self.assertGreaterEqual(_px(_css_decl(r21, "[data-tool=invpayload] .tk-input", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r21, "[data-tool=invpayload] .tk-btn", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r21, "[data-tool=invpayload] .btn", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r21, "[data-tool=invpayload] .tk-tabs [role=tab]", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r21, "[data-tool=invpayload] .tk-check", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(r21, ".ip-privacy-more summary", "min-height")), 44)
        self.assertIn("#0F766E", r21)
        self.assertIn("#475569", r21)
        self.assertIn("#5EEAD4", r21)
        self.assertIn("#CBD5E1", r21)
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

    def test_run_uses_inline_svg_and_asset_version_bumped(self):
        html = _payload_html()
        run = re.search(r'<button[^>]*data-run[\s\S]*?</button>', html)
        self.assertIsNotNone(run)
        self.assertIn("<svg", run.group(0))
        site = json.loads(_read(SITE))
        self.assertNotEqual(str(site.get("asset_version", "1")), "48")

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
            self.assertIn("ip-privacy", html)
            for chip in CHIPS:
                self.assertIn(chip, html)
            self.assertIsNone(re.search(r"\{\{[a-z_]+\}\}", html))


if __name__ == "__main__":
    unittest.main()
