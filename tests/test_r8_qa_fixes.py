#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第 8 輪 QA：全額折扣換算、CSV 單價／金額基準、圖片 HSTS 快取。"""
from __future__ import annotations

import json
import shutil
import socket
import subprocess
import sys
import threading
import time
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import serve  # noqa: E402

TOOL_CORE = ROOT / "static" / "tool-core.js"
TOOL_UI = ROOT / "static" / "tool-ui.js"
HSTS = "max-age=31536000; includeSubDomains"
ASSET_IMAGES = (
    "/assets/apple-touch-icon.png",
    "/assets/icon-192.png",
    "/assets/icon-512.png",
    "/assets/favicon.svg",
)
MIXED_ROWS = (
    "[{name:'A',qty:'1',price:'300',tax:'untaxed'},"
    "{name:'B',qty:'2',price:'210',tax:'taxed'},"
    "{name:'C',qty:'1',price:'99',tax:'taxed'}]"
)


def _free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _header_values(resp, name):
    return [v for k, v in resp["raw_headers"] if k.lower() == name.lower()]


def _node_eval(script):
    proc = subprocess.run(
        ["node", "-e", script],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=str(ROOT),
    )
    return json.loads(proc.stdout)


def _csv_rows(csv_text):
    text = csv_text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
    rows = []
    for line in text.split("\n"):
        rows.append(line.split(","))
    return rows


class FullUntaxedDiscountR8Tests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_full_displayed_untaxed_discount_clears_inclusive_row(self):
        script = (
            "const C=require(%s);"
            "const rows=[{name:'A',qty:'1',price:'31',tax:'taxed'}];"
            "function pack(o){return {ok:o.ok,errors:o.errors||[],"
            "untaxed:o.sum&&o.sum.untaxed,tax:o.sum&&o.sum.tax,taxed:o.sum&&o.sum.taxed,"
            "gross:o.sum&&o.sum.gross,discount:o.sum&&o.sum.discount,net:o.sum&&o.sum.net,"
            "rowNet:o.items&&o.items[0]&&o.items[0].net,rowShare:o.items&&o.items[0]&&o.items[0].discountShare};}"
            "const plain=C.vatOrder(rows,{mode:'untaxed',discountBasis:'untaxed'});"
            "const d29=C.vatOrder(rows,{mode:'untaxed',discount:'29',discountBasis:'untaxed'});"
            "const d30=C.vatOrder(rows,{mode:'untaxed',discount:'30',discountBasis:'untaxed'});"
            "console.log(JSON.stringify({plain:pack(plain),d29:pack(d29),d30:pack(d30)}));"
        ) % json.dumps(str(TOOL_CORE))
        out = _node_eval(script)
        self.assertTrue(out["plain"]["ok"], out["plain"])
        self.assertEqual(out["plain"]["untaxed"], 3000)
        self.assertEqual(out["plain"]["tax"], 100)
        self.assertEqual(out["plain"]["taxed"], 3100)
        self.assertTrue(out["d29"]["ok"], out["d29"])
        self.assertEqual(out["d29"]["taxed"], 100)
        full = out["d30"]
        self.assertTrue(full["ok"], full)
        self.assertEqual(full["gross"], 3000)
        self.assertEqual(full["discount"], 3000)
        self.assertEqual(full["net"], 0)
        self.assertEqual(full["untaxed"], 0)
        self.assertEqual(full["tax"], 0)
        self.assertEqual(full["taxed"], 0)
        self.assertEqual(full["rowNet"], 0)
        self.assertEqual(full["rowShare"], 3100)

    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_full_pretax_discount_succeeds_for_inclusive_prices_1_to_100(self):
        script = (
            "const C=require(%s);"
            "const fails=[];"
            "for(let p=1;p<=100;p++){"
            "  const rows=[{name:'A',qty:'1',price:String(p),tax:'taxed'}];"
            "  const plain=C.vatOrder(rows,{mode:'untaxed',discountBasis:'untaxed'});"
            "  if(!plain.ok){ fails.push({p:p,stage:'plain',err:plain.errors}); continue; }"
            "  const disc=plain.sum.untaxed/100;"
            "  const full=C.vatOrder(rows,{mode:'untaxed',discount:String(disc),discountBasis:'untaxed'});"
            "  if(!full.ok){ fails.push({p:p,disc:disc,err:full.errors}); continue; }"
            "  if(full.sum.untaxed!==0 || full.sum.taxed!==0 || full.sum.net!==0)"
            "    fails.push({p:p,disc:disc,sum:full.sum});"
            "}"
            "console.log(JSON.stringify({n:fails.length,fails:fails.slice(0,8)}));"
        ) % json.dumps(str(TOOL_CORE))
        out = _node_eval(script)
        self.assertEqual(out["n"], 0, out)

    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_full_discount_clears_each_converted_row(self):
        script = (
            "const C=require(%s);"
            "const two=[{name:'A',qty:'1',price:'31',tax:'taxed'},{name:'B',qty:'1',price:'31',tax:'taxed'}];"
            "const mixed=%s;"
            "function pack(o){return {ok:o.ok,errors:o.errors||[],sum:o.sum,"
            "nets:o.items&&o.items.map(i=>i.net),shares:o.items&&o.items.map(i=>i.discountShare)};}"
            "const twoPlain=C.vatOrder(two,{mode:'untaxed',discountBasis:'untaxed'});"
            "const twoFull=C.vatOrder(two,{mode:'untaxed',discount:String(twoPlain.sum.untaxed/100),discountBasis:'untaxed'});"
            "const mixPlain=C.vatOrder(mixed,{mode:'untaxed',discountBasis:'untaxed'});"
            "const mixFull=C.vatOrder(mixed,{mode:'untaxed',discount:String(mixPlain.sum.untaxed/100),discountBasis:'untaxed',remainderTo:'last'});"
            "console.log(JSON.stringify({twoPlain:pack(twoPlain),twoFull:pack(twoFull),mixFull:pack(mixFull)}));"
        ) % (json.dumps(str(TOOL_CORE)), MIXED_ROWS)
        out = _node_eval(script)
        self.assertTrue(out["twoPlain"]["ok"], out["twoPlain"])
        self.assertEqual(out["twoPlain"]["sum"]["untaxed"], 6000)
        self.assertTrue(out["twoFull"]["ok"], out["twoFull"])
        self.assertEqual(out["twoFull"]["sum"]["taxed"], 0)
        self.assertEqual(out["twoFull"]["nets"], [0, 0])
        self.assertEqual(out["twoFull"]["shares"], [3100, 3100])
        self.assertTrue(out["mixFull"]["ok"], out["mixFull"])
        self.assertEqual(out["mixFull"]["sum"]["untaxed"], 0)
        self.assertEqual(out["mixFull"]["sum"]["taxed"], 0)


class CsvBasisLabelsR8Tests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_csv_separates_unit_price_basis_from_converted_amount_basis(self):
        script = (
            "const C=require(%s);"
            "const rows=%s;"
            "const taxed=C.vatOrder(rows,{mode:'taxed',discount:'105',discountBasis:'taxed',remainderTo:'last'});"
            "const untaxed=C.vatOrder(rows,{mode:'untaxed',discount:'105',discountBasis:'untaxed',remainderTo:'last'});"
            "console.log(JSON.stringify({"
            "taxed:{ok:taxed.ok,errors:taxed.errors||[],csv:taxed.ok?C.vatOrderCsv(taxed):''},"
            "untaxed:{ok:untaxed.ok,errors:untaxed.errors||[],csv:untaxed.ok?C.vatOrderCsv(untaxed):''}"
            "}));"
        ) % (json.dumps(str(TOOL_CORE)), MIXED_ROWS)
        out = _node_eval(script)
        self.assertTrue(out["taxed"]["ok"], out["taxed"])
        self.assertTrue(out["untaxed"]["ok"], out["untaxed"])
        self._assert_csv_bases(out["taxed"]["csv"], "含稅", ["未稅", "含稅", "含稅"], ["315", "420", "99"], ["39", "52", "14"], ["276", "368", "85"])
        self._assert_csv_bases(out["untaxed"]["csv"], "未稅", ["未稅", "含稅", "含稅"], ["300", "400", "94"], ["39", "52", "14"], ["261", "348", "80"])

    def _assert_csv_bases(self, csv_text, amount_basis, unit_bases, amounts, discounts, nets):
        rows = _csv_rows(csv_text)
        header = rows[0]
        self.assertEqual(header[3], "單價")
        self.assertEqual(header[4], "單價基準")
        self.assertEqual(header[5], "金額基準")
        self.assertEqual(header[6], "金額")
        self.assertEqual(header[7], "分攤折扣")
        self.assertEqual(header[8], "折扣後金額")
        body = rows[1:-2]
        self.assertEqual(len(body), 3)
        for row, unit_basis, amount, discount, net in zip(body, unit_bases, amounts, discounts, nets):
            self.assertEqual(row[4], unit_basis)
            self.assertEqual(row[5], amount_basis)
            self.assertEqual(row[6], amount)
            self.assertEqual(row[7], discount)
            self.assertEqual(row[8], net)

    def test_docs_describe_csv_unit_and_amount_basis(self):
        docs = (ROOT / "sitekit" / "tooldocs.py").read_text(encoding="utf-8")
        core = TOOL_CORE.read_text(encoding="utf-8")
        ui = TOOL_UI.read_text(encoding="utf-8")
        self.assertIn("單價基準", docs)
        self.assertIn("金額基準", docs)
        self.assertIn("單價基準", core)
        self.assertNotIn("本文由 AI 協助生成", docs)
        self.assertNotIn("本文由 AI 協助生成", core)
        self.assertNotIn("本文由 AI 協助生成", ui)


class AssetImageHstsR8Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = _free_port()
        server_cls = getattr(serve, "QuietThreadingHTTPServer", ThreadingHTTPServer)
        cls.httpd = server_cls(("127.0.0.1", cls.port), serve.Handler)
        cls.httpd.daemon_threads = True
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        deadline = time.time() + 3
        while time.time() < deadline:
            try:
                conn = HTTPConnection("127.0.0.1", cls.port, timeout=0.3)
                conn.request("GET", "/")
                conn.getresponse().read()
                conn.close()
                break
            except OSError:
                time.sleep(0.05)
        else:
            raise RuntimeError("serve.Handler did not start")

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def request(self, method, path, headers=None):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(method, path, headers=headers or {})
        resp = conn.getresponse()
        data = resp.read()
        result = {
            "status": resp.status,
            "body": data,
            "raw_headers": list(resp.getheaders()),
        }
        conn.close()
        return result

    def test_bare_asset_images_send_include_subdomains_and_fresh_validators(self):
        self.assertEqual(serve.SITE_HSTS, HSTS)
        self.assertGreaterEqual(serve.STATIC_ETAG_GENERATION, 5)
        for path in ASSET_IMAGES:
            resp = self.request("GET", path)
            self.assertEqual(resp["status"], 200, path)
            self.assertEqual(_header_values(resp, "Strict-Transport-Security"), [HSTS], path)
            cache = ",".join(_header_values(resp, "Cache-Control")).lower()
            self.assertIn("must-revalidate", cache, path)
            self.assertIn("max-age=0", cache, path)
            self.assertNotIn("max-age=86400", cache, path)
            cdn = ",".join(_header_values(resp, "CDN-Cache-Control")).lower()
            cf_cdn = ",".join(_header_values(resp, "Cloudflare-CDN-Cache-Control")).lower()
            self.assertTrue(cdn, path)
            self.assertTrue(cf_cdn, path)
            self.assertTrue("no-store" in cdn or "must-revalidate" in cdn or "no-cache" in cdn, path)
            self.assertTrue("no-store" in cf_cdn or "must-revalidate" in cf_cdn or "no-cache" in cf_cdn, path)
            etag = _header_values(resp, "ETag")
            self.assertTrue(etag, path)
            self.assertIn(str(serve.STATIC_ETAG_GENERATION), etag[0], path)
            self.assertNotEqual(etag[0].count("-"), 1, path)
            cached = self.request("GET", path, headers={"If-None-Match": etag[0]})
            self.assertEqual(cached["status"], 304, path)
            self.assertEqual(_header_values(cached, "Strict-Transport-Security"), [HSTS], path)
            stale = self.request("GET", path, headers={"If-None-Match": 'W/"1-1"'})
            self.assertEqual(stale["status"], 200, path)
            self.assertEqual(_header_values(stale, "Strict-Transport-Security"), [HSTS], path)

    def test_asset_version_bumped_for_calculator_scripts(self):
        site = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
        self.assertNotEqual(str(site.get("asset_version", "1")), "24")
        home = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("本文由 AI 協助生成", home)


if __name__ == "__main__":
    unittest.main()
