#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第四輪 UX：服務頁首屏、摘要卡圖示與合作流程徽章。"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVICES_SRC = ROOT / "content" / "pages" / "services.html"
CSS = ROOT / "static" / "style.css"
PUBLIC_SERVICES = ROOT / "public" / "services" / "index.html"
AI_LABEL = "本文由 AI 協助生成"
OLD_LEAD = "全程遠端進行。你提供網站或程式碼的存取方式，以及服務商的測試／正式環境資訊，我們在測試環境做好、驗證過，再上線。"
JUMP_CARDS = (
    ("#items", "可以協助的問題"),
    ("#who", "適合哪些網站"),
    ("#prepare", "需要準備什麼"),
    ("#contact", "如何開始詢問"),
)
CTA_LABELS = ("建立我的串接需求", "直接聯絡", "看合作流程")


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


def _hero(html: str) -> str:
    match = re.search(r'<section class="page-hero">([\s\S]*?)</section>', html)
    if not match:
        raise AssertionError("missing services page hero")
    return match.group(1)


def _svg_paths(block: str) -> list[str]:
    return re.findall(r"<svg\b[^>]*>[\s\S]*?</svg>", block)


class ServicesHeroSourceTests(unittest.TestCase):
    def test_hero_lead_is_two_concise_lines(self):
        html = _read(SERVICES_SRC)
        hero = _hero(html)
        self.assertNotIn(OLD_LEAD, html)
        lead = re.search(r'<p class="lead">([\s\S]*?)</p>', hero)
        self.assertIsNotNone(lead)
        lead_html = lead.group(1)
        self.assertIn("<br", lead_html)
        lines = [re.sub(r"<[^>]+>", "", part).strip() for part in re.split(r"<br\s*/?>", lead_html)]
        lines = [line for line in lines if line]
        self.assertEqual(len(lines), 2, lines)
        for line in lines:
            self.assertLessEqual(len(line), 28, line)
            self.assertRegex(line, r"[\u4e00-\u9fff]")
        self.assertIn("遠端", "".join(lines))
        self.assertIn("測試", "".join(lines))

    def test_hero_ctas_keep_labels_and_add_inline_svg(self):
        hero = _hero(_read(SERVICES_SRC))
        actions = re.search(r'<div class="actions svc-hero-act">([\s\S]*?)</div>', hero)
        self.assertIsNotNone(actions)
        block = actions.group(1)
        self.assertIn('href="#inq-builder"', block)
        self.assertIn('href="#contact-methods"', block)
        self.assertIn('href="#process"', block)
        self.assertIn("data-inq-jump", block)
        for label in CTA_LABELS:
            self.assertIn(label, block)
            anchor = re.search(
                r'<a\b[^>]*>[\s\S]*?' + re.escape(label) + r"[\s\S]*?</a>",
                block,
            )
            self.assertIsNotNone(anchor, label)
            self.assertIn("<svg", anchor.group(0), label)
            self.assertIn('aria-hidden="true"', anchor.group(0), label)
            self.assertRegex(anchor.group(0), r'stroke-width="1\.[68]"')
        self.assertEqual(block.count("<svg"), 3)

    def test_summary_cards_have_distinct_inline_svg_icons(self):
        hero = _hero(_read(SERVICES_SRC))
        nav = re.search(r'<nav class="svc-jump"[^>]*>([\s\S]*?)</nav>', hero)
        self.assertIsNotNone(nav)
        block = nav.group(1)
        icons = []
        for href, title in JUMP_CARDS:
            card = re.search(
                r'<a href="%s">([\s\S]*?)</a>' % re.escape(href),
                block,
            )
            self.assertIsNotNone(card, href)
            self.assertIn(title, card.group(1))
            svgs = _svg_paths(card.group(1))
            self.assertEqual(len(svgs), 1, title)
            self.assertIn('aria-hidden="true"', svgs[0])
            self.assertRegex(svgs[0], r'stroke-width="1\.[68]"')
            path = re.search(r"<svg\b[^>]*>([\s\S]*?)</svg>", svgs[0]).group(1)
            icons.append(re.sub(r"\s+", "", path))
        self.assertEqual(len(set(icons)), 4, icons)


class ServicesProcessSourceTests(unittest.TestCase):
    def test_process_keeps_numbered_badges(self):
        html = _read(SERVICES_SRC)
        process = re.search(r'<ol class="process[^"]*">([\s\S]*?)</ol>', html)
        self.assertIsNotNone(process)
        block = process.group(1)
        for number, title in (
            ("01", "需求確認"),
            ("02", "測試環境串接"),
            ("03", "上線"),
            ("04", "維護"),
        ):
            self.assertIn('<span class="pr-n">%s</span>' % number, block)
            self.assertIn(title, block)
        self.assertIn('id="process"', html)

    def test_starter_kit_steps_use_numbered_badges(self):
        html = _read(SERVICES_SRC)
        kit = re.search(r'<section class="sk-kit"[\s\S]*?</section>', html)
        self.assertIsNotNone(kit)
        self.assertIn("付款與交付方式", kit.group(0))
        self.assertRegex(kit.group(0), r'<ol class="[^"]*process[^"]*"')
        self.assertIn('<span class="pr-n">01</span>', kit.group(0))
        self.assertIn('<span class="pr-n">02</span>', kit.group(0))
        self.assertIn('<span class="pr-n">03</span>', kit.group(0))


class ServicesCssTests(unittest.TestCase):
    def test_hero_and_jump_cards_are_compact_and_tappable(self):
        css = _read(CSS)
        self.assertIn("/* R4 services", css)
        r4 = css[css.find("/* R4 services") :]
        self.assertRegex(r4, r"\.pg-services \.page-hero \.wrap\{[^}]*padding-top:\s*(1[6-9]|2[0-8])px")
        self.assertRegex(r4, r"\.svc-jump a\{[^}]*min-height:\s*4[4-9]px")
        self.assertRegex(r4, r"\.svc-jump-ic\{[^}]*width:\s*4[4-9]px")
        self.assertRegex(r4, r"\.svc-jump-ic\{[^}]*height:\s*4[4-9]px")
        self.assertRegex(r4, r"\.svc-hero-act \.btn\{[^}]*min-height:\s*4[4-9]px")
        self.assertIn("minmax(0,1fr)", r4.replace(" ", ""))
        self.assertRegex(r4, r"\.svc-jump a\{[^}]*min-width:\s*0")

    def test_process_badges_are_44px_and_meet_contrast(self):
        css = _read(CSS)
        r4 = css[css.find("/* R4 services") :]
        width = _css_decl(r4, ".pg-services .pr-n", "width")
        height = _css_decl(r4, ".pg-services .pr-n", "height")
        self.assertGreaterEqual(_px(width), 44)
        self.assertGreaterEqual(_px(height), 44)
        light_fg = _css_color(_css_decl(r4, ".pg-services .pr-n", "color"))
        light_bg = _css_color(_css_decl(r4, ".pg-services .pr-n", "background"))
        self.assertGreaterEqual(_contrast_ratio(light_fg, light_bg), 4.5)
        dark_fg = _css_color(_css_decl(r4, "[data-theme=dark] .pg-services .pr-n", "color"))
        dark_bg = _css_color(_css_decl(r4, "[data-theme=dark] .pg-services .pr-n", "background"))
        self.assertGreaterEqual(_contrast_ratio(dark_fg, dark_bg), 4.5)
        jump_fg = _css_color(_css_decl(r4, ".svc-jump-ic", "color"))
        jump_bg = _css_color(_css_decl(r4, ".svc-jump-ic", "background"))
        self.assertGreaterEqual(_contrast_ratio(jump_fg, jump_bg), 4.5)
        dark_jump_fg = _css_color(_css_decl(r4, "[data-theme=dark] .svc-jump-ic", "color"))
        dark_jump_bg = _css_color(_css_decl(r4, "[data-theme=dark] .svc-jump-ic", "background"))
        self.assertGreaterEqual(_contrast_ratio(dark_jump_fg, dark_jump_bg), 4.5)

    def test_mobile_services_layout_avoids_horizontal_overflow(self):
        css = _read(CSS)
        r4 = css[css.find("/* R4 services") :]
        self.assertRegex(r4, r"@media \(max-width:640px\)")
        mobile = r4[r4.find("@media (max-width:640px)") :]
        self.assertRegex(mobile, r"\.svc-hero-act\{[^}]*flex-wrap:\s*wrap")
        self.assertRegex(mobile, r"\.svc-jump\{[^}]*grid-template-columns:\s*repeat\(2,\s*minmax\(0,\s*1fr\)\)")
        self.assertRegex(mobile, r"\.pg-services \.process li\{[^}]*min-width:\s*0")
        self.assertNotRegex(mobile, r"overflow-x:\s*scroll")

    def test_no_ai_disclaimer_or_english_ui_in_changed_sources(self):
        for path in (SERVICES_SRC, CSS):
            text = _read(path)
            self.assertNotIn(AI_LABEL, text, path.name)
            self.assertNotIn("AI 協助", text, path.name)
        html = _read(SERVICES_SRC)
        self.assertNotIn("Get started", html)
        self.assertNotIn("Contact us", html)
        self.assertIn("建立我的串接需求", html)
        self.assertIn("代串接與維護服務", html)


class BuiltServicesPageTests(unittest.TestCase):
    def test_built_services_page_has_visual_hero_cards_and_no_ai_label(self):
        if not PUBLIC_SERVICES.is_file():
            self.skipTest("尚未產生 public/services/index.html")
        html = _read(PUBLIC_SERVICES)
        self.assertNotIn(AI_LABEL, html)
        self.assertNotIn("AI 協助", html)
        self.assertNotIn(OLD_LEAD, html)
        hero = _hero(html)
        self.assertIn("<br", hero)
        self.assertEqual(hero.count("<svg"), 7)
        for href, title in JUMP_CARDS:
            self.assertIn('href="%s"' % href, hero)
            self.assertIn(title, hero)
        for label in CTA_LABELS:
            self.assertIn(label, hero)
        self.assertIn('class="pr-n"', html)
        self.assertIn("需求確認", html)
        self.assertIsNone(re.search(r"\{\{[a-z_]+\}\}", html))


if __name__ == "__main__":
    unittest.main()
