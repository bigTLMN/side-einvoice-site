#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P2：電子發票加值中心費率比較＋月發票張數試算器（/pricing-calculator/）。

檢查頁面 SEO（title、description、canonical、OG／Twitter、JSON-LD）、sitemap、站內入口，
並以 Node 執行 static/fee-calculator.js 驗證級距比對與月費換算。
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
PATH = "/pricing-calculator/"
LD_RE = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)

# 以官網公開費率手算的預期值（含稅月均）：volume -> {provider: monthly or None}
EXPECTED = {
    0: {"ezpay": 0, "ecpay": 315, "amego": 0},
    50: {"ezpay": 60, "ecpay": 315, "amego": 99},
    300: {"ezpay": 360, "ecpay": 315, "amego": 199},
    417: {"ezpay": 500, "ecpay": 525, "amego": 199},
    600: {"ezpay": 720, "ecpay": 525, "amego": 199},
    1000: {"ezpay": 1000, "ecpay": 525, "amego": 199},
    3000: {"ezpay": 1000, "ecpay": 1050, "amego": 199},
    3500: {"ezpay": 1500, "ecpay": 1050, "amego": 199},
    10000: {"ezpay": 1500, "ecpay": 1050, "amego": 199},
    10001: {"ezpay": 1500, "ecpay": None, "amego": 199},
}


def build():
    subprocess.run([sys.executable, "build.py"], cwd=ROOT, check=True, capture_output=True)


def page():
    return (PUBLIC / PATH.strip("/") / "index.html").read_text(encoding="utf-8")


def meta(doc, attr, key):
    m = re.search(r'<meta %s="%s" content="([^"]*)"' % (attr, re.escape(key)), doc)
    return html_lib.unescape(m.group(1)) if m else ""


class FeeCalculatorPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build()
        cls.doc = page()

    def test_seo_meta(self):
        title = html_lib.unescape(re.search(r"<title>(.*?)</title>", self.doc).group(1))
        self.assertEqual(title, "電子發票加值中心費率比較與月張數試算器｜台灣發票金流串接筆記")
        desc = meta(self.doc, "name", "description")
        self.assertIn("費率", desc)
        self.assertIn("2026-12-28", desc)
        self.assertIn('<link rel="canonical" href="%s%s">' % (BASE, PATH), self.doc)
        for attr, key in (("property", "og:title"), ("property", "og:description"), ("property", "og:url"),
                          ("name", "twitter:title"), ("name", "twitter:description")):
            self.assertTrue(meta(self.doc, attr, key), key)
        self.assertEqual(meta(self.doc, "property", "og:url"), BASE + PATH)
        self.assertEqual(meta(self.doc, "property", "og:title"), title)
        self.assertNotIn("noindex", self.doc)
        self.assertEqual(len(re.findall(r"<h1[ >]", self.doc)), 1)

    def test_jsonld(self):
        lds = [json.loads(x) for x in LD_RE.findall(self.doc)]
        types = [x.get("@type") for x in lds]
        self.assertIn("WebApplication", types)
        self.assertIn("BreadcrumbList", types)
        self.assertIn("FAQPage", types)
        faq = next(x for x in lds if x["@type"] == "FAQPage")
        visible = html_lib.unescape(re.sub(r"<[^>]+>", "", self.doc))
        for q in faq["mainEntity"]:
            self.assertIn(q["name"], visible)
            self.assertIn(q["acceptedAnswer"]["text"], visible)

    def test_disclosures_and_sources(self):
        for text in ("參考公開費率／實際以各家官網最新公告為準", "查詢基準日：2026-12-28",
                     "https://cinv.ezpay.com.tw/", "https://www.ecpay.com.tw/Business/invoice_fee",
                     "https://invoice.amego.tw/plan", "2026/12/31", "未稅"):
            self.assertIn(text, self.doc, text)
        self.assertIn('src="/assets/fee-calculator.js', self.doc)
        self.assertIn('href="/assets/fee-calculator.css', self.doc)

    def test_controls(self):
        for n in ("50", "300", "1000", "3000", "10000"):
            self.assertIn('data-fc-preset="%s"' % n, self.doc)
        for v in ("b2c", "b2b", "api"):
            self.assertIn('name="fc-need" value="%s"' % v, self.doc)
        self.assertIn('id="fc-volume"', self.doc)
        self.assertIn('id="fc-range"', self.doc)

    def test_sitemap_and_entries(self):
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        locs = [e.text for e in ET.parse(PUBLIC / "sitemap.xml").getroot().findall("s:url/s:loc", ns)]
        self.assertIn(BASE + PATH, locs)
        robots = (PUBLIC / "robots.txt").read_text(encoding="utf-8")
        self.assertNotIn("Disallow: /pricing-calculator", robots)
        home = (PUBLIC / "index.html").read_text(encoding="utf-8")
        self.assertIn('class="btn btn-primary" href="/pricing-calculator/"', home)
        self.assertNotIn('href="/assets/fee-calculator.css', home)
        self.assertIn("fc-entry", home)
        for rel in ("articles/ecpay-vs-ezpay-vs-tradevan", "articles/amego-einvoice-api-integration-notes", "about"):
            doc = (PUBLIC / rel / "index.html").read_text(encoding="utf-8")
            self.assertIn('href="/pricing-calculator/"', doc, rel)
        search = json.loads((PUBLIC / "assets" / "search.json").read_text(encoding="utf-8"))
        self.assertTrue(any(x.get("u") == PATH for x in search))

    def test_member_untouched(self):
        self.assertIn("/_member/member.js", self.doc)


@unittest.skipUnless(shutil.which("node"), "需要 Node.js 驗證前端試算邏輯")
class FeeCalculationTest(unittest.TestCase):
    def run_js(self, volumes):
        script = (
            "const fc=require(%s);"
            "const vs=%s;"
            "const out={};"
            "for(const v of vs){out[v]=fc.compare(v).map(r=>({id:r.id,monthly:r.monthly,plan:r.plan,lowest:r.lowest}));}"
            "out.parse=[fc.parseVolume('1,000'),fc.parseVolume('abc'),fc.parseVolume('-1'),fc.parseVolume(''),fc.parseVolume('1000001'),fc.parseVolume('0')];"
            "out.addon=[fc.addonCost(100),fc.addonCost(500),fc.addonCost(650)];"
            "console.log(JSON.stringify(out));"
        ) % (json.dumps(str(ROOT / "static" / "fee-calculator.js")), json.dumps(volumes))
        res = subprocess.run(["node", "-e", script], check=True, capture_output=True, text=True)
        return json.loads(res.stdout)

    def test_tiers(self):
        out = self.run_js(list(EXPECTED))
        for v, exp in EXPECTED.items():
            rows = {r["id"]: r for r in out[str(v)]}
            for pid, monthly in exp.items():
                got = rows[pid]["monthly"]
                if monthly is None:
                    self.assertIsNone(got, (v, pid))
                else:
                    self.assertAlmostEqual(got, monthly, places=6, msg=(v, pid, rows[pid]["plan"]))
        rows300 = {r["id"]: r for r in out["300"]}
        self.assertTrue(rows300["amego"]["lowest"])
        self.assertFalse(rows300["ezpay"]["lowest"])
        self.assertIn("精算型", rows300["ezpay"]["plan"])
        self.assertIn("請洽詢業務", {r["id"]: r for r in out["10001"]}["ecpay"]["plan"])

    def test_parse_and_addons(self):
        out = self.run_js([1])
        self.assertEqual(out["parse"], [1000, None, None, None, None, 0])
        self.assertEqual(out["addon"][0]["cost"], 300)
        self.assertEqual(out["addon"][1]["cost"], 600)
        self.assertEqual(out["addon"][2]["cost"], 900)


if __name__ == "__main__":
    unittest.main()
