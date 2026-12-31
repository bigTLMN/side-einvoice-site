#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第五輪 UX：雷達頁首屏、異動清單優先、CTA 層級。"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RADAR_SRC = ROOT / "sitekit" / "radar.py"
CSS = ROOT / "static" / "style.css"
PUBLIC_RADAR = ROOT / "public" / "radar" / "index.html"
AI_LABEL = "本文由 AI 協助生成"
H1 = "金流與電子發票異動雷達"
OLD_H1 = "台灣金流與電子發票 API 異動雷達"
VALUE_H = "這份雷達在幫你看什麼"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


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


def _css_color(value: str) -> tuple[float, float, float, float]:
    value = value.strip()
    hex_match = re.fullmatch(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})", value)
    if hex_match:
        raw = hex_match.group(1)
        if len(raw) == 3:
            raw = "".join(ch * 2 for ch in raw)
        rgb = tuple(int(raw[i : i + 2], 16) for i in (0, 2, 4))
        return (float(rgb[0]), float(rgb[1]), float(rgb[2]), 1.0)
    rgba_match = re.fullmatch(
        r"rgba?\(\s*([0-9.]+)\s*,\s*([0-9.]+)\s*,\s*([0-9.]+)(?:\s*,\s*([0-9.]+))?\s*\)",
        value,
    )
    if not rgba_match:
        raise AssertionError("unsupported CSS color: %s" % value)
    alpha = float(rgba_match.group(4)) if rgba_match.group(4) is not None else 1.0
    return (
        float(rgba_match.group(1)),
        float(rgba_match.group(2)),
        float(rgba_match.group(3)),
        alpha,
    )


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


def _index_body_src() -> str:
    src = _read(RADAR_SRC)
    match = re.search(r"def index_body\([\s\S]*?\n\ndef ", src)
    if not match:
        raise AssertionError("missing index_body")
    return match.group(0)


def _hero(html: str) -> str:
    match = re.search(r'<section class="page-hero">([\s\S]*?)</section>', html)
    if not match:
        raise AssertionError("missing radar page hero")
    return match.group(1)


def _r5(css: str) -> str:
    marker = "/* R5 radar"
    idx = css.find(marker)
    if idx < 0:
        raise AssertionError("missing R5 radar CSS block")
    return css[idx:]


class RadarHeroSourceTests(unittest.TestCase):
    def test_hero_drops_eyebrow_and_uses_concise_heading(self):
        body = _index_body_src()
        self.assertNotIn("公開來源情報", body)
        self.assertIn(H1, _read(RADAR_SRC))
        self.assertNotIn(OLD_H1, body)
        self.assertIn("<h1>%s</h1>", body)

    def test_hero_lead_is_two_concise_lines(self):
        body = _index_body_src()
        lead = re.search(r'<p class="lead">([\s\S]*?)</p>', body)
        self.assertIsNotNone(lead)
        lead_html = lead.group(1)
        self.assertIn("<br", lead_html)
        lines = [re.sub(r"<[^>]+>", "", part).strip() for part in re.split(r"<br\s*/?>", lead_html)]
        lines = [line for line in lines if line]
        self.assertEqual(len(lines), 2, lines)
        for line in lines:
            self.assertLessEqual(len(line), 28, line)
            self.assertRegex(line, r"[\u4e00-\u9fff]")

    def test_hero_ctas_are_rss_primary_and_tools_secondary_with_icons(self):
        body = _index_body_src()
        actions = re.search(r'<p class="radar-hero-act">([\s\S]*?)</p>', body)
        self.assertIsNotNone(actions)
        block = actions.group(1)
        self.assertIn('class="btn btn-primary"', block)
        self.assertIn("訂閱 RSS", block)
        self.assertIn('href="/radar/feed.xml"', block)
        self.assertIn('class="btn btn-ghost"', block)
        self.assertIn("免費檢查工具", block)
        self.assertIn('href="/tools/"', block)
        self.assertNotIn("聯絡我們", block)
        self.assertNotIn("使用免費檢查工具", block)
        self.assertEqual(block.count('class="btn '), 2)
        self.assertEqual(block.count("<svg"), 2)
        for label in ("訂閱 RSS", "免費檢查工具"):
            anchor = re.search(
                r'<a\b[^>]*>[\s\S]*?' + re.escape(label) + r"[\s\S]*?</a>",
                block,
            )
            self.assertIsNotNone(anchor, label)
            self.assertIn("<svg", anchor.group(0), label)
            self.assertIn('aria-hidden="true"', anchor.group(0), label)
            self.assertRegex(anchor.group(0), r'stroke-width="1\.[68]"')


class RadarOrderSourceTests(unittest.TestCase):
    def test_latest_feed_comes_before_value_explainer(self):
        body = _index_body_src()
        template = re.search(r'return """([\s\S]*?)""" %', body)
        self.assertIsNotNone(template)
        html = template.group(1)
        hero_end = html.find("</section>")
        self.assertGreater(hero_end, 0)
        feed_slot = html.find("%s", hero_end)
        value_at = html.find(VALUE_H)
        archive_at = html.find("radar-archive")
        self.assertGreater(feed_slot, hero_end)
        self.assertGreater(value_at, 0)
        self.assertGreater(archive_at, 0)
        self.assertLess(feed_slot, value_at, "latest feed must render above the explainer")
        self.assertLess(value_at, archive_at, "explainer stays above the archive")
        self.assertIn('class="radar-latest"', body)

    def test_explainer_keeps_three_cards(self):
        body = _index_body_src()
        points = re.search(r'<ul class="radar-points">([\s\S]*?)</ul>', body)
        self.assertIsNotNone(points)
        self.assertEqual(points.group(1).count("<li>"), 3)
        self.assertIn("只收公開來源", points.group(1))
        self.assertIn("先評分再刊登", points.group(1))
        self.assertIn("對回站內工具", points.group(1))


class RadarCssTests(unittest.TestCase):
    def test_hero_padding_is_tighter_on_mobile(self):
        r5 = _r5(_read(CSS))
        self.assertRegex(r5, r"\.pg-radar \.page-hero \.wrap\{[^}]*padding-top:\s*(1[6-9]|2[0-8])px")
        self.assertRegex(r5, r"@media \(max-width:640px\)")
        mobile = r5[r5.find("@media (max-width:640px)") :]
        self.assertRegex(mobile, r"\.pg-radar \.page-hero \.wrap\{[^}]*padding-top:\s*(1[0-6])px")
        self.assertRegex(mobile, r"\.pg-radar \.page-hero \.wrap\{[^}]*padding-bottom:\s*(1[2-9]|2[0-4])px")

    def test_explainer_cards_use_three_column_desktop_grid(self):
        r5 = _r5(_read(CSS))
        self.assertRegex(
            r5,
            r"\.radar-points\{[^}]*grid-template-columns:\s*repeat\(3,\s*minmax\(0,\s*1fr\)\)",
        )
        self.assertIn("minmax(0,1fr)", r5.replace(" ", ""))

    def test_mobile_ctas_wrap_cleanly_with_18px_icons(self):
        r5 = _r5(_read(CSS))
        self.assertRegex(r5, r"\.radar-hero-act \.btn\{[^}]*min-height:\s*4[4-9]px")
        self.assertRegex(r5, r"\.radar-hero-act \.btn \.ic\{[^}]*width:\s*18px")
        self.assertRegex(r5, r"\.radar-hero-act \.btn \.ic\{[^}]*height:\s*18px")
        mobile = r5[r5.find("@media (max-width:640px)") :]
        self.assertRegex(mobile, r"\.radar-hero-act\{[^}]*flex-wrap:\s*wrap")
        self.assertRegex(mobile, r"\.radar-hero-act \.btn\{[^}]*white-space:\s*normal")
        self.assertNotRegex(mobile, r"\.radar-hero-act\{[^}]*flex-wrap:\s*nowrap")
        self.assertNotRegex(mobile, r"\.radar-hero-act \.btn\{[^}]*white-space:\s*nowrap")

    def test_tap_targets_and_contrast_meet_hard_rules(self):
        css = _read(CSS)
        r5 = _r5(css)
        self.assertGreaterEqual(_px(_css_decl(r5, ".radar-hero-act .btn", "min-height")), 44)
        self.assertGreaterEqual(_px(_css_decl(css, ".btn", "height")), 44)
        light_fg = _css_color(_css_decl(css, ".btn-primary", "color"))
        light_bg = _css_color(_css_decl(css, ".btn-primary", "background"))
        self.assertGreaterEqual(_contrast_ratio(light_fg, light_bg), 4.5)
        dark_fg = _css_color(_css_decl(css, "[data-theme=dark] .btn-primary", "color"))
        dark_bg = _css_color(_css_decl(css, "[data-theme=dark] .btn-primary", "background"))
        self.assertGreaterEqual(_contrast_ratio(dark_fg, dark_bg), 4.5)
        ghost_fg = _css_color("#0F172A")
        ghost_bg = _css_color("#FFFFFF")
        self.assertGreaterEqual(_contrast_ratio(ghost_fg, ghost_bg), 4.5)
        dark_ghost_fg = _css_color("#E8EEF6")
        dark_ghost_bg = _css_color("#101A2B")
        self.assertGreaterEqual(_contrast_ratio(dark_ghost_fg, dark_ghost_bg), 4.5)

    def test_mobile_radar_layout_avoids_horizontal_overflow(self):
        r5 = _r5(_read(CSS))
        mobile = r5[r5.find("@media (max-width:640px)") :]
        self.assertRegex(r5, r"\.pg-radar \.page-hero,.pg-radar \.radar-hero-act\{[^}]*max-width:\s*100%")
        self.assertNotRegex(r5, r"\.pg-radar \.radar-page\{[^}]*max-width:\s*100%")
        self.assertNotRegex(r5, r"\.pg-radar \.radar-page,.pg-radar \.page-hero")
        self.assertRegex(mobile, r"\.radar-points\{[^}]*grid-template-columns:\s*minmax\(0,\s*1fr\)")
        self.assertRegex(r5, r"\.radar-hero-act \.btn\{[^}]*min-width:\s*0")
        self.assertNotRegex(mobile, r"overflow-x:\s*scroll")

    def test_no_ai_disclaimer_or_english_ui_in_changed_sources(self):
        for path in (RADAR_SRC, CSS):
            text = _read(path)
            self.assertNotIn(AI_LABEL, text, path.name)
            self.assertNotIn("AI 協助", text, path.name)
        body = _index_body_src()
        self.assertNotIn("Subscribe", body)
        self.assertNotIn("Free tools", body)
        self.assertIn("訂閱 RSS", body)
        self.assertIn(H1, _read(RADAR_SRC))


class BuiltRadarPageTests(unittest.TestCase):
    def test_built_radar_page_has_feed_first_and_no_ai_label(self):
        if not PUBLIC_RADAR.is_file():
            self.skipTest("尚未產生 public/radar/index.html")
        html = _read(PUBLIC_RADAR)
        self.assertNotIn(AI_LABEL, html)
        self.assertNotIn("AI 協助", html)
        self.assertNotIn("AI 生成", html)
        self.assertNotIn("公開來源情報", _hero(html))
        self.assertIn("<h1>%s</h1>" % H1, html)
        hero = _hero(html)
        self.assertIn("<br", hero)
        self.assertEqual(hero.count("<svg"), 2)
        self.assertIn("訂閱 RSS", hero)
        self.assertIn("免費檢查工具", hero)
        self.assertNotIn("聯絡我們", hero)
        feed_at = html.find('class="radar-latest"')
        value_at = html.find(VALUE_H)
        item_at = html.find('class="radar-item"')
        self.assertGreater(feed_at, 0)
        self.assertGreater(item_at, feed_at)
        self.assertLess(feed_at, value_at)
        self.assertLess(item_at, value_at)
        self.assertIn('lang="zh-Hant-TW"', html)
        self.assertIsNone(re.search(r"\{\{[a-z_]+\}\}", html))


if __name__ == "__main__":
    unittest.main()
