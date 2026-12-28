#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""綠界 ECPay vs 藍新 NewebPay 金流手續費比較＋手續費試算（/compare/ecpay-vs-newebpay/）。

檢查頁面 SEO（title、description、canonical、OG、Article／FAQPage JSON-LD）、官方來源連結、
費率查詢日期、sitemap、首頁／工具首頁／頁尾站內入口，並以 Node 執行 static/gateway-compare.js
驗證依官方公開費率與捨入規則手算的預期值。
"""
from __future__ import annotations

import html as html_lib
import json
import re
import shutil
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PUBLIC = ROOT / "public"
BASE = "https://einvoice.tmfdesk.com"
PATH = "/compare/ecpay-vs-newebpay/"
LD_RE = re.compile(r'<script type="application/ld\+json">(.*?)<\/script>', re.S)

OFFICIAL_SOURCES = (
    "https://www.ecpay.com.tw/Business/payment_fees",
    "https://support.ecpay.com.tw/4809/",
    "https://www.ecpay.com.tw/Announcement/DetailAnnouncement?nID=6300",
    "https://www.newebpay.com/website/Page/content/service_fare",
    "https://www.newebpay.com/website/Page/content/product_use_rule",
)

# 依官方公開費率手算（含稅）：(輸入, 綠界每月, 藍新每月)
EXPECTED = [
    ({"amount": 100000, "count": 100, "method": "credit"}, 2988, 2800),
    ({"amount": 100000, "count": 100, "method": "applepay"}, 2988, 2800),
    ({"amount": 30000, "count": 60, "method": "credit"}, 926, 840),
    ({"amount": 3000, "count": 100, "method": "credit"}, 625, 100),
    ({"amount": 100000, "count": 100, "method": "atm", "atmKind": "smart"}, 1575, 1000),
    ({"amount": 3000, "count": 100, "method": "atm", "atmKind": "smart"}, 1575, 1000),
    ({"amount": 10000, "count": 1, "method": "atm", "atmKind": "transfer"}, 105, 20),
    ({"amount": 100000, "count": 100, "method": "cvs_code"}, 3255, 2800),
    ({"amount": 100000, "count": 100, "method": "cvs_barcode"}, 1680, 2000),
    ({"amount": 100000, "count": 100, "method": "mix",
      "mix": {"credit": 60, "atm": 20, "cvs_code": 10, "cvs_barcode": 10}}, 2601.5, 2360),
]


def build():
    subprocess.run([sys.executable, "build.py"], cwd=ROOT, check=True, capture_output=True)


def page():
    return (PUBLIC / PATH.strip("/") / "index.html").read_text(encoding="utf-8")


def meta(doc, attr, key):
    m = re.search(r'<meta %s="%s" content="([^"]*)"' % (attr, re.escape(key)), doc)
    return html_lib.unescape(m.group(1)) if m else ""


class GatewayComparePageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build()
        cls.doc = page()

    def test_seo_meta(self):
        title = html_lib.unescape(re.search(r"<title>(.*?)</title>", self.doc).group(1))
        self.assertIn("綠界 ECPay vs 藍新 NewebPay", title)
        desc = meta(self.doc, "name", "description")
        self.assertIn("手續費", desc)
        self.assertIn("2026-12-28", desc)
        self.assertIn('<link rel="canonical" href="%s%s">' % (BASE, PATH), self.doc)
        for attr, key in (("property", "og:title"), ("property", "og:description"), ("property", "og:url"),
                          ("property", "og:type"), ("name", "twitter:title"), ("name", "twitter:description")):
            self.assertTrue(meta(self.doc, attr, key), key)
        self.assertEqual(meta(self.doc, "property", "og:url"), BASE + PATH)
        self.assertEqual(meta(self.doc, "property", "og:type"), "article")
        self.assertNotIn("noindex", self.doc)
        self.assertEqual(len(re.findall(r"<h1[ >]", self.doc)), 1)

    def test_jsonld_article_and_faq(self):
        lds = [json.loads(x) for x in LD_RE.findall(self.doc)]
        types = [x.get("@type") for x in lds]
        self.assertIn("Article", types)
        self.assertIn("BreadcrumbList", types)
        self.assertIn("FAQPage", types)
        article = next(x for x in lds if x["@type"] == "Article")
        self.assertEqual(article["dateModified"], "2026-12-28")
        self.assertEqual(article["url"], BASE + PATH)
        faq = next(x for x in lds if x["@type"] == "FAQPage")
        visible = html_lib.unescape(re.sub(r"<[^>]+>", "", self.doc))
        self.assertGreaterEqual(len(faq["mainEntity"]), 4)
        for q in faq["mainEntity"]:
            self.assertIn(q["name"], visible)
            self.assertIn(q["acceptedAnswer"]["text"], visible)

    def test_sources_date_and_no_guessed_rates(self):
        for url in OFFICIAL_SOURCES:
            self.assertIn('href="%s"' % url, self.doc, url)
        self.assertIn("費率查詢日期：2026-12-28", self.doc)
        self.assertIn("依官方核定／專案報價", self.doc)
        for text in ("2.75%", "未稅", "2.8%", "31 元", "28 元", "16 元", "20 元", "信用卡訂單處理費"):
            self.assertIn(text, self.doc, text)
        self.assertIn('src="/assets/gateway-compare.js', self.doc)
        self.assertIn('href="/assets/gateway-compare.css', self.doc)
        self.assertIn('href="/assets/fee-calculator.css', self.doc)

    def test_calculator_controls(self):
        for el in ("gw-amount", "gw-count", "gw-method", "gw-tier", "gw-atm",
                   "gw-mix-credit", "gw-mix-atm", "gw-mix-cvs_code", "gw-mix-cvs_barcode"):
            self.assertIn('id="%s"' % el, self.doc, el)
        for v in ("credit", "atm", "cvs_code", "cvs_barcode", "applepay", "mix"):
            self.assertIn('<option value="%s">' % v, self.doc, v)
        for out in ("ecpay-monthly", "neweb-monthly", "diff-monthly", "diff-annual", "ecpay-rate", "neweb-rate"):
            self.assertIn('data-gw-out="%s"' % out, self.doc, out)

    def test_sitemap_and_internal_links(self):
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        locs = [e.text for e in ET.parse(PUBLIC / "sitemap.xml").getroot().findall("s:url/s:loc", ns)]
        self.assertIn(BASE + PATH, locs)
        robots = (PUBLIC / "robots.txt").read_text(encoding="utf-8")
        self.assertNotIn("Disallow: /compare", robots)
        home = (PUBLIC / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="/compare/ecpay-vs-newebpay/"', home)
        tools = (PUBLIC / "tools" / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="/compare/ecpay-vs-newebpay/"', tools)
        footer = re.search(r"<footer.*?</footer>", home, re.S).group(0)
        self.assertIn('href="/compare/ecpay-vs-newebpay/"', footer)
        # 每一頁的頁尾都有入口
        about = (PUBLIC / "about" / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="/compare/ecpay-vs-newebpay/"', re.search(r"<footer.*?</footer>", about, re.S).group(0))
        search = json.loads((PUBLIC / "assets" / "search.json").read_text(encoding="utf-8"))
        self.assertTrue(any(x.get("u") == PATH for x in search))

    def test_services_offers_untouched(self):
        services = (PUBLIC / "services" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="offers"', services)


@unittest.skipUnless(shutil.which("node"), "需要 Node.js 驗證前端試算邏輯")
class GatewayCalculationTest(unittest.TestCase):
    def run_js(self, cases):
        script = (
            "const g=require(%s);"
            "const cs=%s;"
            "const out=cs.map(c=>{const r=g.estimate(c);return {e:r.ecpay.monthly,lo:r.ecpay.low,hi:r.ecpay.high,"
            "range:r.ecpay.range,n:r.newebpay.monthly,d:r.diffMonthly,rows:r.rows.map(x=>x.count)};});"
            "out.push({parse:[g.parseNumber('1,000'),g.parseNumber('abc'),g.parseNumber('-1'),g.parseNumber('')],"
            "alloc:g.allocate(7,[60,20,10,10]),contract:(()=>{const r=g.estimate({amount:100000,count:100,method:'credit',tier:'contract'});"
            "return [r.ecpay.low,r.ecpay.high,r.ecpay.range];})()});"
            "console.log(JSON.stringify(out));"
        ) % (json.dumps(str(ROOT / "static" / "gateway-compare.js")), json.dumps(cases))
        res = subprocess.run(["node", "-e", script], check=True, capture_output=True, text=True)
        return json.loads(res.stdout)

    def test_expected_fees(self):
        out = self.run_js([c[0] for c in EXPECTED])
        for (case, ec, nw), got in zip(EXPECTED, out):
            self.assertAlmostEqual(got["e"], ec, places=6, msg=case)
            self.assertAlmostEqual(got["n"], nw, places=6, msg=case)
            self.assertAlmostEqual(got["d"], ec - nw, places=6, msg=case)
        extra = out[-1]
        self.assertEqual(extra["parse"], [1000, None, None, None])
        self.assertEqual(sum(extra["alloc"]), 7)
        self.assertEqual(extra["contract"], [2043, 2988, True])


if __name__ == "__main__":
    unittest.main()
