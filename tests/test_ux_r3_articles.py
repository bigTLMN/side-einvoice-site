#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第三輪 UX：教學文章索引的服務商篩選、卡片辨識與觸控尺寸。"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build.py"
CSS = ROOT / "static" / "style.css"
APP_JS = ROOT / "static" / "app.js"
ICONS = ROOT / "sitekit" / "icons.py"
PUBLIC_LIST = ROOT / "public" / "articles" / "index.html"
AI_LABEL = "本文由 AI 協助生成"

PROVIDERS = (
    ("ecpay", "綠界 ECPay", "8"),
    ("newebpay", "藍新 NewebPay", "5"),
    ("ezpay", "ezPay", "4"),
    ("amego", "光貿 Amego", "1"),
)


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


def _list_html() -> str:
    if PUBLIC_LIST.is_file():
        return _read(PUBLIC_LIST)
    raise unittest.SkipTest("尚未產生 public/articles/index.html")


def _apply_js() -> str:
    src = _read(APP_JS)
    start = src.find("function apply(")
    end = src.find("$$(\".fchip\").forEach(function (b) {\n      b.addEventListener", start)
    if start < 0 or end < 0:
        raise AssertionError("apply() not found in app.js")
    return src[start:end]


class ArticlesProviderFilterSourceTests(unittest.TestCase):
    def test_sidebar_lists_providers_before_topics(self):
        build = _read(BUILD)
        self.assertRegex(
            build,
            r'g2=group\("服務商",\s*"provider",\s*prov_opts\),\s*g1=group\("技術主題"',
        )
        self.assertIn('group("範例語言", "lang", lang_opts)', build)
        self.assertIn("{g2}{g1}{g3}", build)

    def test_mobile_provider_grid_sits_directly_below_search(self):
        build = _read(BUILD)
        self.assertIn('class="kb-prov"', build)
        self.assertIn('aria-label="依服務商篩選"', build)
        search_at = build.find('class="kb-search"')
        prov_at = build.find('class="kb-prov"')
        stats_at = build.find('class="kb-stats"')
        self.assertGreater(prov_at, search_at)
        self.assertGreater(stats_at, prov_at)
        self.assertIn('"provider"', build)
        self.assertIn("fchip-check", build)
        self.assertIn('icon("check"', build)

    def test_provider_buttons_keep_counts_and_aria_pressed(self):
        build = _read(BUILD)
        self.assertIn('aria-pressed="false"', build)
        self.assertIn('data-filter="%s"', build)
        self.assertIn("fchip-n", build)
        self.assertIn('p["id"] in a["providers"]', build)

    def test_apply_count_excludes_visible_provider_buttons(self):
        apply_src = _apply_js()
        self.assertIn("data-filter-n", apply_src)
        self.assertRegex(apply_src, r'\["lang"\]')
        self.assertNotRegex(
            apply_src,
            r'\["provider",\s*"lang"\]\.filter',
        )
        self.assertIn("kb-prov", apply_src)
        self.assertIn('state.provider', apply_src)
        self.assertIn('params.get(k)', _read(APP_JS))
        self.assertIn('data-view', _read(APP_JS))
        self.assertIn('topic', _read(APP_JS))

    def test_existing_filter_urls_and_controls_remain(self):
        build = _read(BUILD)
        app = _read(APP_JS)
        self.assertIn('data-filter="topic"', build)
        self.assertIn('group("範例語言", "lang", lang_opts)', build)
        self.assertIn('data-view="card"', build)
        self.assertIn('data-view="list"', build)
        self.assertIn("更多篩選", build)
        self.assertIn('id="kb-sort"', build)
        self.assertIn('id="kb-more"', build)
        self.assertIn('["provider", "lang"]', app)
        self.assertIn('p.set(k, state[k])', app)
        self.assertIn("/articles/", build)


class ArticlesCardSourceTests(unittest.TestCase):
    def test_index_cards_put_provider_badges_first_and_use_topic_icons(self):
        build = _read(BUILD)
        self.assertIn("def index_badges(", build)
        self.assertIn("閱讀教學", build)
        self.assertIn('icon(TOPIC[a["primary"]]["icon"]', build)
        self.assertIn("index=True", build)
        icons = _read(ICONS)
        for name in ("invoice", "card", "truck", "shield", "webhook", "bug", "check"):
            self.assertIn('"%s":' % name, icons)

    def test_homepage_cards_keep_original_read_label(self):
        build = _read(BUILD)
        self.assertIn("閱讀全文", build)
        latest = build[build.find("{{latest_articles}}") : build.find("{{latest_articles}}") + 180]
        self.assertIn("card(a)", latest)
        self.assertNotIn("index=True", latest)


class ArticlesCssTests(unittest.TestCase):
    def test_mobile_provider_grid_metrics(self):
        css = _read(CSS)
        self.assertIn(".kb-prov", css)
        self.assertRegex(
            css,
            r"\.kb-prov\{[^}]*grid-template-columns:\s*repeat\(2,\s*minmax\(0,\s*1fr\)\)",
        )
        self.assertRegex(css, r"\.kb-prov\{[^}]*gap:\s*8px")
        height = _css_decl(css, ".kb-prov .fchip", "height")
        self.assertGreaterEqual(_px(height), 48)
        self.assertRegex(css, r"\.kb-prov\{[^}]*display:\s*none")

    def test_selected_provider_uses_mint_and_checkmark(self):
        css = _read(CSS)
        selected = None
        for selector in (
            ".pchip[aria-pressed=true]",
            ".kb-prov .fchip[aria-pressed=true]",
            '.fchip[data-filter=provider][aria-pressed=true]',
        ):
            rules = _css_rules(css, selector)
            if rules:
                selected = rules[-1]
                break
        self.assertIsNotNone(selected, "missing selected provider chip rule")
        self.assertEqual(_decl(selected, "background").upper(), "#CCFBF1")
        self.assertEqual(_decl(selected, "color").upper(), "#0D655E")
        self.assertRegex(css, r"\.fchip-check\{[^}]*width:\s*16px")
        self.assertRegex(css, r"\.fchip-check\{[^}]*height:\s*16px")
        self.assertRegex(
            css,
            r"\[aria-pressed=true\][^{]*\.fchip-check\{[^}]*display:\s*(inline-flex|inline-block|block)",
        )

    def test_selected_provider_contrast_meets_aa_in_light_and_dark(self):
        css = _read(CSS)
        light_bg = _css_color("#CCFBF1")
        light_fg = _css_color("#0D655E")
        self.assertGreaterEqual(_contrast_ratio(light_fg, light_bg), 4.5)
        dark_rule = None
        for selector in (
            "[data-theme=dark] .pchip[aria-pressed=true]",
            "[data-theme=dark] .kb-prov .fchip[aria-pressed=true]",
        ):
            rules = _css_rules(css, selector)
            if rules:
                dark_rule = rules[-1]
                break
        self.assertIsNotNone(dark_rule, "missing dark-mode selected provider rule")
        dark_bg = _css_color(_decl(dark_rule, "background"))
        dark_fg = _css_color(_decl(dark_rule, "color"))
        self.assertGreaterEqual(_contrast_ratio(dark_fg, dark_bg), 4.5)

    def test_touch_targets_are_at_least_44px(self):
        css = _read(CSS)
        checks = (
            (".kb-ftoggle", "min-height"),
            (".kb-vbtn", "min-height"),
            (".kb-sort select", "min-height"),
            (".kb-quick .fchip", "min-height"),
            (".fchip", "min-height"),
        )
        for selector, prop in checks:
            value = None
            for block in _css_rules(css, selector):
                if re.search(r"(?:^|;)" + re.escape(prop) + r":", block) or re.search(
                    r"(?:^|;)height:", block
                ):
                    try:
                        value = _decl(block, prop)
                    except AssertionError:
                        value = _decl(block, "height")
            self.assertIsNotNone(value, "missing size for %s" % selector)
            self.assertGreaterEqual(_px(value), 44, selector)
        self.assertRegex(css, r"\.kb-vbtn \.ic\{[^}]*width:\s*18px")
        self.assertIn("更多篩選", _read(BUILD))
        self.assertNotRegex(
            css[css.rfind("/* R3 articles") :] if "/* R3 articles" in css else "",
            r"\.kb-ftoggle-t\{[^}]*clip:\s*rect\(0,\s*0,\s*0,\s*0\)",
        )

    def test_mobile_toolbar_wraps_and_avoids_horizontal_overflow(self):
        css = _read(CSS)
        self.assertIn("minmax(0,1fr)", css.replace(" ", ""))
        r3 = css[css.find("/* R3 articles") :] if "/* R3 articles" in css else css
        self.assertRegex(r3, r"\.kb-bar\{[^}]*flex-wrap:\s*wrap")
        self.assertRegex(r3, r"\.kb-quick\{[^}]*flex-wrap:\s*wrap")
        self.assertNotRegex(r3, r"\.kb-quick \.fchip\{[^}]*white-space:\s*nowrap")
        self.assertRegex(r3, r"\.kb-prov \.fchip\{[^}]*min-width:\s*0")

    def test_featured_card_mobile_puts_copy_above_cover(self):
        css = _read(CSS)
        r3 = css[css.find("/* R3 articles") :] if "/* R3 articles" in css else css
        self.assertRegex(r3, r"\.acard-feat \.acard-body\{[^}]*padding:\s*16px")
        self.assertRegex(r3, r"\.acard-feat \.acard-d\{[^}]*-webkit-line-clamp:\s*2")
        self.assertTrue(
            "order:" in r3 and "acard-feat" in r3,
            "featured mobile card should reorder copy above the cover",
        )

    def test_no_ai_disclaimer_or_english_ui_in_changed_sources(self):
        for path in (BUILD, CSS, APP_JS, ICONS):
            text = _read(path)
            self.assertNotIn(AI_LABEL, text, path.name)
            self.assertNotIn("AI 協助", text, path.name)
        build = _read(BUILD)
        self.assertNotIn("More filters", build)
        self.assertNotIn("Read more", build)
        self.assertIn("更多篩選", build)
        self.assertIn("閱讀教學", build)
        self.assertIn("依服務商篩選", build)


class BuiltArticlesIndexTests(unittest.TestCase):
    def test_built_index_shows_four_providers_with_counts(self):
        html = _list_html()
        self.assertNotIn(AI_LABEL, html)
        self.assertIn('class="kb-prov"', html)
        search_at = html.find('class="kb-search"')
        prov_at = html.find('class="kb-prov"')
        filters_at = html.find('class="kb-filters"')
        self.assertGreater(prov_at, search_at)
        self.assertGreater(filters_at, prov_at)
        panel = re.search(r'id="kb-fpanel">(.*?)</aside>', html, flags=re.S)
        self.assertIsNotNone(panel)
        legends = re.findall(r"<legend>([^<]+)</legend>", panel.group(1))
        self.assertEqual(legends[0], "服務商")
        self.assertIn("技術主題", legends)
        self.assertIn("範例語言", legends)
        prov = re.search(r'<div class="kb-prov"[^>]*>(.*?)</div>', html, flags=re.S)
        self.assertIsNotNone(prov)
        block = prov.group(1)
        for pid, label, count in PROVIDERS:
            self.assertIn('data-value="%s"' % pid, block)
            self.assertIn(label, block)
            self.assertIn(">%s</span>" % count, block)
            self.assertIn('aria-pressed="false"', block)
            self.assertIn("<svg", block)
        self.assertEqual(block.count('data-filter="provider"'), 4)
        self.assertIn("閱讀教學", html)
        self.assertIn("/articles/?topic=einvoice", html)
        self.assertIn('href="/articles/"', html)

    def test_amego_card_shows_amego_badge_not_ecpay(self):
        html = _list_html()
        card = re.search(
            r'<li class="acard"[^>]*data-providers="[^"]*amego[^"]*"[^>]*>.*?</li>',
            html,
            flags=re.S,
        )
        self.assertIsNotNone(card)
        badges = re.search(r'<div class="badges">(.*?)</div>', card.group(0), flags=re.S)
        self.assertIsNotNone(badges)
        badge_html = badges.group(1)
        self.assertIn("光貿", badge_html)
        self.assertNotIn("綠界", badge_html)
        self.assertIn("badge-topic", badge_html)
        self.assertIn("<svg", badge_html)
        self.assertIn("閱讀教學", card.group(0))
        self.assertIn('href="/articles/amego-einvoice-api-integration-notes/"', card.group(0))

    def test_comparison_card_lists_applicable_provider_badges(self):
        html = _list_html()
        card = re.search(
            r'<li class="acard"[^>]*>(?:(?!</li>).)*href="/articles/ecpay-vs-ezpay-vs-tradevan/"(?:(?!</li>).)*</li>',
            html,
            flags=re.S,
        )
        self.assertIsNotNone(card)
        badges = re.search(r'<div class="badges">(.*?)</div>', card.group(0), flags=re.S)
        self.assertIsNotNone(badges)
        badge_html = badges.group(1)
        self.assertIn("綠界", badge_html)
        self.assertTrue("ezPay" in badge_html or "藍新" in badge_html)
        first_provider = min(
            i for i in (badge_html.find("綠界"), badge_html.find("ezPay"), badge_html.find("藍新")) if i >= 0
        )
        topic_at = badge_html.find("badge-topic")
        self.assertGreater(topic_at, first_provider)


if __name__ == "__main__":
    unittest.main()
