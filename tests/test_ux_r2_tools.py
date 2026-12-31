#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第二輪 UX：開發者工具箱首屏、工具卡辨識、整卡點擊與用途篩選。"""
from __future__ import annotations

import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
TOOLS = [t for t in SITE["tools"] if t.get("status") == "live"]
TOOLDOCS = ROOT / "sitekit" / "tooldocs.py"
ICONS = ROOT / "sitekit" / "icons.py"
CSS = ROOT / "static" / "tools.css"
STYLE = ROOT / "static" / "style.css"
UI = ROOT / "static" / "tool-ui.js"
PUBLIC_HUB = ROOT / "public" / "tools" / "index.html"
AI_LABEL = "本文由 AI 協助生成"

WIDGET_ICONS = {
    "cmv": "hash",
    "tradesha": "hash",
    "aes": "lock",
    "tradeinfo": "lock",
    "invreq": "invoice",
    "invpayload": "invoice",
    "webhook": "webhook",
    "errcodes": "bug",
    "jsonfmt": "code",
    "urlcodec": "link",
    "taxid": "shield",
    "newebmpg": "layers",
    "ecinv": "flask",
    "vat": "calculator",
}

HUB_IDS = (
    "tools-privacy-h",
    "tk-tool-q",
    "tk-filter-provider",
    "tk-filter-purpose",
    "hub-featured-h",
    "hub-ecpay-h",
    "hub-newebpay-h",
    "hub-debug-h",
)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _hub_html() -> str:
    if PUBLIC_HUB.is_file():
        return _read(PUBLIC_HUB)
    import sys

    sys.path.insert(0, str(ROOT))
    from sitekit import tooldocs

    articles = {}
    for path in (ROOT / "content" / "articles").glob("*.md"):
        text = path.read_text(encoding="utf-8")
        slug_m = re.search(r"^slug:\s*(\S+)", text, re.M)
        title_m = re.search(r"^title:\s*(.+)$", text, re.M)
        short_m = re.search(r"^short:\s*(.+)$", text, re.M)
        if not slug_m or not title_m:
            continue
        title = title_m.group(1).strip()
        short = short_m.group(1).strip() if short_m else title.split("：")[0]
        articles[slug_m.group(1)] = {
            "slug": slug_m.group(1),
            "title": title,
            "short": short,
            "description": "",
        }

    def aurl(article):
        return "/articles/%s/" % article["slug"]

    return tooldocs.index_body(TOOLS, aurl, articles)


def _cards(html: str) -> list[str]:
    return re.findall(
        r'<li class="tk-hub-item"[^>]*>.*?</li>',
        html,
        flags=re.S,
    )


def _purpose_match_js() -> str:
    src = _read(UI)
    match = re.search(
        r"function purposeMatch\(li, purpose\) \{.*?\n    \}",
        src,
        flags=re.S,
    )
    if not match:
        raise AssertionError("purposeMatch() not found in tool-ui.js")
    return match.group(0)


class ToolsHubHeroTests(unittest.TestCase):
    def test_hero_copy_is_compact_and_privacy_uses_details(self):
        html = _hub_html()
        src = _read(TOOLDOCS)
        self.assertIn("<h1>開發者工具箱</h1>", html)
        self.assertIn("綠界、藍新與電子發票串接工具，全部在瀏覽器本機運算。", html)
        self.assertNotIn("涵蓋綠界與藍新，全部在瀏覽器本機運算，方便對照官方規格。", html)
        header = re.search(r'<header class="tk-hd">.*?</header>', html, flags=re.S)
        self.assertIsNotNone(header)
        self.assertNotIn('class="chip"', header.group(0))
        self.assertIn('id="tools-privacy-h"', html)
        self.assertRegex(html, r'<details[^>]*class="[^"]*tk-privacy-more')
        self.assertIn("本機運算・不上傳資料", html)
        self.assertIn("請使用測試金鑰", html)
        self.assertIn('aria-labelledby="tools-privacy-h"', html)
        self.assertIn("shield", src)
        self.assertIn("<details", src)
        self.assertNotIn(AI_LABEL, html)
        self.assertNotIn(AI_LABEL, src)

    def test_featured_shortcuts_are_compact_two_column(self):
        html = _hub_html()
        featured = re.search(
            r'<section class="tk-hub-featured".*?</section>', html, flags=re.S
        )
        self.assertIsNotNone(featured)
        block = featured.group(0)
        self.assertIn('href="/tools/ecpay-checkmacvalue/"', block)
        self.assertIn('href="/tools/einvoice-payload/"', block)
        self.assertNotIn("本機計算或驗證綠界檢查碼", block)
        self.assertNotIn("組出綠界 B2C 發票 Data JSON", block)
        css = _read(CSS)
        self.assertRegex(
            css,
            r"\.tk-hub-featured-list\{[^}]*grid-template-columns:\s*repeat\(2",
        )
        mobile = css[css.find("@media (max-width:760px)") :]
        self.assertNotRegex(
            mobile.split("@media")[0] if mobile else "",
            r"\.tk-hub-featured-list\{[^}]*minmax\(0,\s*1fr\)",
        )

    def test_hub_mobile_gutter_is_16px(self):
        css = _read(CSS)
        self.assertRegex(
            css,
            r"\[data-tools-hub\][^{]*\{[^}]*padding-left:\s*16px",
        )
        self.assertRegex(
            css,
            r"\[data-tools-hub\][^{]*\{[^}]*padding-right:\s*16px",
        )


class ToolsHubCardTests(unittest.TestCase):
    def test_icons_exist_for_new_and_mapped_widgets(self):
        icons = _read(ICONS)
        for name in ("hash", "lock", "invoice", "webhook", "bug", "code", "link", "shield", "layers", "flask", "calculator", "search", "arrow"):
            self.assertIn('"%s":' % name, icons)
        self.assertEqual(len(TOOLS), 14)
        self.assertEqual(set(WIDGET_ICONS), {t["widget"] for t in TOOLS})

    def test_fourteen_cards_have_icons_badges_and_short_titles(self):
        html = _hub_html()
        cards = _cards(html)
        self.assertEqual(len(cards), 14)
        by_slug = {t["slug"]: t for t in TOOLS}
        for card in cards:
            href = re.search(r'href="/tools/([^"/]+)/"', card)
            self.assertIsNotNone(href)
            tool = by_slug[href.group(1)]
            icon_name = WIDGET_ICONS[tool["widget"]]
            self.assertIn("<svg", card)
            self.assertIn('class="tk-card-ic"', card)
            self.assertIn(tool.get("category_label", ""), card)
            self.assertIn(">%s</a>" % tool["short"], card)
            self.assertIn('data-purpose="%s"' % tool["purpose"], card)
            self.assertIn("data-tool-card", card)
            self.assertIn("data-text=", card)
            self.assertIn(tool["description"].lower()[:12], card.lower())
            chips = re.findall(r'<span class="chip">([^<]+)</span>', card)
            self.assertLessEqual(len(chips), 2, tool["slug"])
            self.assertNotIn("本機運算", chips)
            self.assertNotIn(">相關教學</a>", card)
            self.assertIn("<summary>相關教學</summary>", card)
            self.assertIn(icon_name, _read(TOOLDOCS) + _read(ICONS))

    def test_provider_counts_and_visual_badges(self):
        html = _hub_html()
        self.assertEqual(html.count('data-provider="ecpay"'), 5)
        self.assertEqual(html.count('data-provider="newebpay"'), 3)
        self.assertEqual(html.count('data-provider=""'), 6)
        css = _read(CSS)
        self.assertIn(".tk-prov-ecpay", css)
        self.assertIn(".tk-prov-newebpay", css)
        self.assertIn(".tk-prov-generic", css)
        self.assertIn("var(--c-tip)", css)
        self.assertIn("var(--c-note)", css)

    def test_full_card_click_keeps_article_links_independent(self):
        html = _hub_html()
        css = _read(CSS)
        cards = _cards(html)
        self.assertTrue(cards)
        for card in cards:
            open_links = re.findall(r'<a[^>]+href="/tools/[^"]+/"', card)
            self.assertEqual(len(open_links), 1, card[:180])
            self.assertIn('class="tk-card-link"', card)
            self.assertIn("開啟工具", card)
            self.assertNotRegex(card, r'<a[^>]*class="btn btn-primary btn-sm"[^>]*>開啟工具')
            tuts = re.findall(r'<a class="tk-tut" href="(/articles/[^"]+)">([^<]+)</a>', card)
            self.assertTrue(tuts)
            for _href, label in tuts:
                self.assertNotEqual(label, "相關教學")
                self.assertGreaterEqual(len(label), 4)
        self.assertRegex(css, r"\.tk-card-link::after\{[^}]*position:\s*absolute")
        self.assertRegex(css, r"\.tk-tut\{[^}]*z-index:\s*2")
        self.assertRegex(css, r"\.tk-tut\{[^}]*min-height:\s*44px")
        self.assertRegex(css, r"\.tk-card:focus-within\{[^}]*outline:\s*3px")

    def test_related_article_urls_are_preserved(self):
        html = _hub_html()
        for tool in TOOLS:
            card = next(c for c in _cards(html) if 'href="/tools/%s/"' % tool["slug"] in c)
            for slug in tool.get("articles", []):
                self.assertIn('href="/articles/%s/"' % slug, card, tool["slug"])

    def test_grid_breakpoints_and_card_metrics(self):
        css = _read(CSS)
        self.assertRegex(
            css,
            r"\.tk-index-grid\{[^}]*repeat\(3,\s*minmax\(0,\s*1fr\)\)",
        )
        self.assertRegex(css, r"@media \(max-width:1099px\)\{[^}]*\.tk-index-grid")
        self.assertRegex(
            css,
            r"@media \(max-width:760px\)\{[^}]*\.tk-index-grid\{[^}]*minmax\(0,\s*1fr\)",
        )
        self.assertRegex(css, r"\.tk-index-grid\{[^}]*gap:\s*16px")
        self.assertRegex(css, r"\.tk-card\{[^}]*padding:\s*16px")
        self.assertRegex(css, r"\.tk-card\{[^}]*border-radius:\s*var\(--r-lg\)")
        self.assertRegex(css, r"\.tk-card h3\{[^}]*font-size:\s*18px")
        self.assertRegex(css, r"\.tk-card h3\{[^}]*font-weight:\s*700")
        self.assertRegex(css, r"\.tk-card-ic\{[^}]*width:\s*44px")
        self.assertRegex(css, r"\.tk-card-ic\{[^}]*height:\s*44px")
        self.assertRegex(css, r"\.tk-card:hover\{[^}]*border-color:\s*var\(--brand\)")
        self.assertRegex(css, r"\.tk-card:hover\{[^}]*box-shadow:\s*var\(--sh-2\)")


class ToolsHubFilterTests(unittest.TestCase):
    def test_search_and_purpose_controls(self):
        html = _hub_html()
        src = _read(TOOLDOCS)
        for hid in HUB_IDS:
            self.assertIn('id="%s"' % hid, html)
        self.assertIn('placeholder="搜尋 CheckMacValue、AES、統編…"', html)
        self.assertIn('data-tool-search', html)
        self.assertIn('data-filter-provider', html)
        self.assertIn('data-filter-purpose', html)
        self.assertIn('data-hub-count', html)
        self.assertIn('aria-live="polite"', html)
        self.assertIn('<option value="calc">稅額試算</option>', html)
        self.assertIn("search", src)
        self.assertIn('value="checksum"', html)
        self.assertIn('value="debug"', html)
        self.assertRegex(html, r'data-hub-count[^>]*>顯示 14／14 個工具<')

    def test_search_sits_before_featured_and_cards(self):
        html = _hub_html()
        search_at = html.find('id="tk-tool-q"')
        featured_at = html.find('class="tk-hub-featured"')
        card_at = html.find("data-tool-card")
        privacy_at = html.find('id="tools-privacy-h"')
        self.assertGreater(search_at, privacy_at)
        self.assertGreater(featured_at, search_at)
        self.assertGreater(card_at, featured_at)

    def test_filter_css_mobile_two_column_and_control_heights(self):
        css = _read(CSS)
        self.assertRegex(
            css,
            r"\[data-tools-hub\][^{]*#tk-tool-q[^{]*\{[^}]*height:\s*48px",
        )
        self.assertRegex(
            css,
            r"\[data-tools-hub\][^{]*select\.tk-input[^{]*\{[^}]*height:\s*44px",
        )
        self.assertIn("minmax(0,1fr)", css)
        mobile = ""
        for query in ("@media (max-width:640px)", "@media (max-width:760px)"):
            idx = css.find(query)
            if idx >= 0:
                mobile += css[idx : idx + 800]
        self.assertRegex(
            css,
            r"\.tk-hub-filters\{[^}]*minmax\(0,\s*1fr\)\s+minmax\(0,\s*1fr\)",
        )
        self.assertIn(".tk-hub-q", css)

    def test_purpose_match_does_not_fallback_across_debug_category(self):
        script = r"""
const src = %s;
eval(src);
function li(purpose, text) {
  return { getAttribute(name) {
    if (name === "data-purpose") return purpose;
    if (name === "data-text") return text;
    return "";
  }};
}
const formatTool = li("format", "json 格式化 通用 · api 除錯 debug format");
const taxid = li("lookup", "統編與載具驗證器 通用 · 電子發票格式 debug lookup");
const webhook = li("debug", "webhook 檢視器 通用 · api 除錯 debug");
const vat = li("calc", "5%% 營業稅試算器 calc");
const out = {
  formatDebug: purposeMatch(formatTool, "debug"),
  taxidDebug: purposeMatch(taxid, "debug"),
  webhookDebug: purposeMatch(webhook, "debug"),
  vatCalc: purposeMatch(vat, "calc"),
  vatDebug: purposeMatch(vat, "debug"),
  empty: purposeMatch(formatTool, "")
};
console.log(JSON.stringify(out));
""" % json.dumps(_purpose_match_js())
        proc = subprocess.run(
            ["node", "-e", script],
            check=True,
            capture_output=True,
            text=True,
        )
        out = json.loads(proc.stdout)
        self.assertFalse(out["formatDebug"])
        self.assertFalse(out["taxidDebug"])
        self.assertTrue(out["webhookDebug"])
        self.assertTrue(out["vatCalc"])
        self.assertFalse(out["vatDebug"])
        self.assertTrue(out["empty"])

    def test_count_copy_uses_fullwidth_slash(self):
        ui = _read(UI)
        hub = ui[ui.find("function initToolsHub") : ui.find("function initToolsHub") + 1800]
        self.assertIn("顯示 ", hub)
        self.assertIn("／", hub)
        self.assertNotIn('" / "', hub)
        self.assertNotIn("' / '", hub)

    def test_no_ai_disclaimer_in_changed_sources(self):
        for path in (TOOLDOCS, ICONS, CSS, UI, PUBLIC_HUB):
            if path.is_file():
                self.assertNotIn(AI_LABEL, _read(path), path.name)
                self.assertNotIn("AI 協助", _read(path), path.name)


class ToolsHubSearchIndexTests(unittest.TestCase):
    def test_search_keywords_remain_in_data_text(self):
        html = _hub_html()
        cards = _cards(html)
        blob = " ".join(cards).lower()
        self.assertIn("checkmacvalue", blob)
        self.assertIn("tradesha", blob)
        self.assertIn("統編", blob)
        for tool in TOOLS:
            card = next(c for c in cards if "/tools/%s/" % tool["slug"] in c)
            text = re.search(r'data-text="([^"]*)"', card)
            self.assertIsNotNone(text, tool["slug"])
            hay = text.group(1)
            self.assertIn(tool["title"].lower(), hay)
            self.assertIn(tool["description"].lower()[:16], hay)


if __name__ == "__main__":
    unittest.main()
