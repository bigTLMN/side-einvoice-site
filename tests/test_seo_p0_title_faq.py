#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SEO P0 回歸：首頁標題納入綠界／藍新／ezPay；文章「先看結論」、可見常見問題與 FAQPage JSON-LD 一致。"""
from __future__ import annotations

import html as html_lib
import json
import re
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public"
BASE = "https://einvoice.tmfdesk.com"
KEYWORDS = ("綠界", "藍新", "ezPay")
REQUIRED = ("ecpay-einvoice-api-tutorial", "ecpay-logistics-cvs-tutorial")

LD_RE = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)


def meta(page: str, attr: str, key: str) -> str:
    m = re.search(r'<meta %s="%s" content="([^"]*)"' % (attr, re.escape(key)), page)
    return html_lib.unescape(m.group(1)) if m else ""


def jsonld(page: str):
    return [json.loads(x) for x in LD_RE.findall(page)]


def visible_text(fragment: str) -> str:
    fragment = re.sub(r'<a class="anchor".*?</a>', "", fragment, flags=re.S)
    fragment = re.sub(r"</?(?:strong|em|b|i|code|a|span|small|mark|kbd|sub|sup)(?:\s[^>]*)?/?>", "", fragment)
    fragment = re.sub(r"<[^>]+>", " ", fragment)
    return re.sub(r"\s+", " ", html_lib.unescape(fragment)).strip()


class _FaqParser(HTMLParser):
    """擷取產生出來的 <section class="article-faq"> 內的 h3.faq-q / p.faq-a。"""

    def __init__(self):
        super().__init__()
        self.in_faq = False
        self.buf = None
        self.cur_q = None
        self.pairs = []
        self.sections = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class", "")
        if tag == "section" and "article-faq" in cls.split():
            self.in_faq = True
            self.sections += 1
        elif self.in_faq and tag == "h3" and "faq-q" in cls.split():
            self.buf = ["q", ""]
        elif self.in_faq and tag == "p" and "faq-a" in cls.split():
            self.buf = ["a", ""]

    def handle_endtag(self, tag):
        if self.buf and tag in ("h3", "p"):
            if self.buf[0] == "q":
                self.cur_q = self.buf[1].strip()
            else:
                self.pairs.append((self.cur_q, self.buf[1].strip()))
            self.buf = None
        if tag == "section" and self.in_faq:
            self.in_faq = False

    def handle_data(self, data):
        if self.buf is not None:
            self.buf[1] += data


def content_faq(page: str):
    """文章本文既有的「常見問題」（h2 常見問題 + h3 Qn：…）。"""
    m = re.search(r'<h2 id="([^"]+)">常見問題', page)
    if not m:
        return []
    rest = page[m.end():]
    nxt = re.search(r"<h2[ >]", rest)
    sec = rest[: nxt.start()] if nxt else rest
    parts = re.split(r'<h3 id="[^"]+">(.*?)</h3>', sec, flags=re.S)
    out = []
    for i in range(1, len(parts) - 1, 2):
        q = re.sub(r"^Q\d+\s*[：:]\s*", "", visible_text(parts[i]))
        out.append((q, visible_text(parts[i + 1])))
    return out


class SeoP0TitleFaqTest(unittest.TestCase):
    guides = {}

    @classmethod
    def setUpClass(cls):
        subprocess.run([sys.executable, str(ROOT / "build.py")], cwd=ROOT, check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        cls.guides = json.loads((ROOT / "data" / "article-guides.json").read_text(encoding="utf-8"))["articles"]

    def test_homepage_title_keywords_consistent_and_concise(self):
        page = (PUBLIC / "index.html").read_text(encoding="utf-8")
        title = html_lib.unescape(re.search(r"<title>(.*?)</title>", page).group(1))
        for kw in KEYWORDS:
            self.assertIn(kw, title)
            self.assertIn(kw, meta(page, "property", "og:title"))
            self.assertIn(kw, meta(page, "name", "twitter:title"))
            self.assertIn(kw, meta(page, "name", "description"))
        self.assertEqual(title, meta(page, "property", "og:title"))
        self.assertEqual(title, meta(page, "name", "twitter:title"))
        self.assertEqual(meta(page, "name", "description"), meta(page, "property", "og:description"))
        self.assertLessEqual(len(title), 40, title)
        self.assertTrue(title.startswith("台灣發票金流串接筆記"), title)
        for kw in KEYWORDS:
            self.assertEqual(title.count(kw), 1, "標題關鍵字重複堆砌：" + kw)
        self.assertEqual(page.count("<title>"), 1)

    def test_article_titles_keep_site_name_suffix(self):
        page = (PUBLIC / "articles" / REQUIRED[0] / "index.html").read_text(encoding="utf-8")
        title = html_lib.unescape(re.search(r"<title>(.*?)</title>", page).group(1))
        self.assertTrue(title.endswith("｜台灣發票金流串接筆記"), title)

    def test_guides_cover_all_articles_including_required(self):
        slugs = {p.parent.name for p in PUBLIC.glob("articles/*/index.html")}
        for slug in REQUIRED:
            self.assertIn(slug, self.guides)
        self.assertEqual(set(self.guides), slugs)

    def test_each_target_article_has_tldr_visible_faq_and_matching_faqpage(self):
        for slug in sorted(self.guides):
            with self.subTest(slug=slug):
                page = (PUBLIC / "articles" / slug / "index.html").read_text(encoding="utf-8")
                self.assertEqual(page.count('class="tldr"'), 1)
                self.assertIn("先看結論", page)
                # 先看結論位於文章標題之後、內文之前
                self.assertLess(page.index("<h1>"), page.index('class="tldr"'))
                self.assertLess(page.index('class="tldr"'), page.index('<div class="content">'))

                faqs = [x for x in jsonld(page) if x.get("@type") == "FAQPage"]
                self.assertEqual(len(faqs), 1, "FAQPage JSON-LD 應恰好一份")
                ld_pairs = [(e["name"], e["acceptedAnswer"]["text"]) for e in faqs[0]["mainEntity"]]
                self.assertGreaterEqual(len(ld_pairs), 2)

                parser = _FaqParser()
                parser.feed(page)
                if self.guides[slug].get("faq_from_content"):
                    self.assertEqual(parser.sections, 0, "本文已有常見問題，不應重複產生")
                    visible = content_faq(page)
                    self.assertEqual(len(re.findall(r"<h2[^>]*>常見問題", page)), 1)
                else:
                    self.assertEqual(parser.sections, 1)
                    visible = parser.pairs
                    expected = [tuple(x) for x in self.guides[slug]["faq"]]
                    self.assertEqual(visible, expected)
                self.assertEqual(ld_pairs, visible, "FAQPage JSON-LD 與頁面可見常見問題不一致")

                ids = re.findall(r'\sid="([^"]+)"', page)
                self.assertEqual(len(ids), len(set(ids)), "頁面有重複 id")

    def test_canonical_in_head_and_sitemap_consistent(self):
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        locs = [e.text for e in ET.parse(PUBLIC / "sitemap.xml").getroot().findall("s:url/s:loc", ns)]
        self.assertGreater(len(locs), 0)
        for loc in locs:
            path = loc[len(BASE):]
            target = PUBLIC / path.strip("/") / "index.html" if not path.endswith((".xml", ".txt")) else PUBLIC / path.strip("/")
            if path in ("/", ""):
                target = PUBLIC / "index.html"
            self.assertTrue(target.is_file(), loc)
            if target.suffix != ".html":
                continue
            page = target.read_text(encoding="utf-8")
            head = page[: page.index("</head>")]
            m = re.search(r'<link rel="canonical" href="([^"]+)"', head)
            self.assertIsNotNone(m, "canonical 不在 <head>：" + loc)
            self.assertEqual(m.group(1), loc)
            self.assertNotIn('rel="canonical"', page[page.index("</head>"):])


if __name__ == "__main__":
    unittest.main()
