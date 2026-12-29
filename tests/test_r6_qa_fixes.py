#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第 6 輪 QA：混合訂單折扣基準、含稅小數整數稅額、數量溢位、/assets/ 圖片 HSTS。"""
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


class MixedDiscountBasisR6Tests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_mixed_order_uses_explicit_taxed_discount_basis(self):
        script = (
            "const C=require(%s);"
            "const rows=%s;"
            "function pack(o){return {ok:o.ok,errors:o.errors||[],basis:o.discountBasis,"
            "discount:o.discount,sumDiscount:o.sum&&o.sum.discount,sumTaxed:o.sum&&o.sum.taxed,"
            "basisTotal:o.items&&o.items.reduce((a,i)=>a+i.discountShareBasis,0),"
            "csv:o.ok?C.vatOrderCsv(o):''};}"
            "const taxed=C.vatOrder(rows,{mode:'taxed',discount:'105',discountBasis:'taxed'});"
            "const omitted=C.vatOrder(rows,{mode:'taxed',discount:'105'});"
            "console.log(JSON.stringify({taxed:pack(taxed),omitted:pack(omitted)}));"
        ) % (json.dumps(str(TOOL_CORE)), MIXED_ROWS)
        out = _node_eval(script)
        taxed = out["taxed"]
        self.assertTrue(taxed["ok"], taxed)
        self.assertEqual(taxed["basis"], "taxed")
        self.assertEqual(taxed["discount"], 10500)
        self.assertEqual(taxed["basisTotal"], 10500)
        self.assertEqual(taxed["sumTaxed"], 72900)
        self.assertEqual(taxed["sumDiscount"], 10500)
        self.assertIn(",105,", taxed["csv"].replace("\r", ""))
        self.assertNotIn("NaN", taxed["csv"])

    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_mixed_order_uses_explicit_untaxed_discount_basis(self):
        script = (
            "const C=require(%s);"
            "const rows=%s;"
            "const o=C.vatOrder(rows,{mode:'untaxed',discount:'105',discountBasis:'untaxed'});"
            "console.log(JSON.stringify({ok:o.ok,errors:o.errors||[],basis:o.discountBasis,"
            "discount:o.discount,sumDiscount:o.sum&&o.sum.discount,sumTaxed:o.sum&&o.sum.taxed,"
            "basisTotal:o.items&&o.items.reduce((a,i)=>a+i.discountShareBasis,0),"
            "csv:o.ok?C.vatOrderCsv(o):''}));"
        ) % (json.dumps(str(TOOL_CORE)), MIXED_ROWS)
        out = _node_eval(script)
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["basis"], "untaxed")
        self.assertEqual(out["discount"], 10500)
        self.assertEqual(out["basisTotal"], 10500)
        self.assertEqual(out["sumDiscount"], 10500)
        self.assertEqual(out["sumTaxed"], 72300)
        self.assertNotIn("NaN", out["csv"])

    def test_ui_passes_default_mode_as_discount_basis(self):
        ui = TOOL_UI.read_text(encoding="utf-8")
        self.assertIn("discountBasis:", ui)
        self.assertRegex(ui, r"orderMode\s*=\s*radio\(\s*[\"']vat-order-mode[\"']")
        self.assertRegex(
            ui,
            r"vatOrder\(\s*rows\s*,\s*\{[^}]*discountBasis:\s*orderMode",
        )
        self.assertNotIn("本文由 AI 協助生成", ui)


class FractionalInclusiveVatR6Tests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_fractional_inclusive_amount_rounds_tax_to_whole_dollars(self):
        script = (
            "const C=require(%s);"
            "function pack(r){return {ok:r.ok,untaxed:r.untaxed,tax:r.tax,taxed:r.taxed,taxFirst:!!r.taxFirst};}"
            "const single=C.vatSingle('100.50','taxed');"
            "const allow=C.vatAllowance('100.50','taxed');"
            "const order=C.vatOrder([{qty:'1',price:'100.50'}],{mode:'taxed'});"
            "const whole=C.vatSingle('100','taxed');"
            "const csv=order.ok?C.vatOrderCsv(order):'';"
            "console.log(JSON.stringify({single:pack(single),allow:pack(allow),"
            "order:order.ok?{ok:true,untaxed:order.items[0].untaxed,tax:order.items[0].tax,"
            "taxed:order.items[0].taxed,warnings:order.warnings}: {ok:false,errors:order.errors},"
            "whole:pack(whole),csv:csv}));"
        ) % json.dumps(str(TOOL_CORE))
        out = _node_eval(script)
        for key in ("single", "allow"):
            row = out[key]
            self.assertTrue(row["ok"], row)
            self.assertEqual(row["tax"] % 100, 0, key)
            self.assertEqual(row["untaxed"], 9550, key)
            self.assertEqual(row["tax"], 500, key)
            self.assertEqual(row["taxed"], 10050, key)
            self.assertEqual(row["untaxed"] + row["tax"], row["taxed"], key)
        order = out["order"]
        self.assertTrue(order["ok"], order)
        self.assertEqual(order["untaxed"], 9550)
        self.assertEqual(order["tax"], 500)
        self.assertEqual(order["taxed"], 10050)
        self.assertTrue(any("整數元" in msg for msg in order["warnings"]), order["warnings"])
        self.assertNotIn("4.5", out["csv"])
        self.assertIn(",5,", out["csv"].replace("\r", ""))
        self.assertEqual(out["whole"]["untaxed"], 9500)
        self.assertEqual(out["whole"]["tax"], 500)

    def test_docs_and_ui_describe_whole_dollar_tax_for_fractional_inclusive(self):
        docs = (ROOT / "sitekit" / "tooldocs.py").read_text(encoding="utf-8")
        ui = TOOL_UI.read_text(encoding="utf-8")
        core = TOOL_CORE.read_text(encoding="utf-8")
        self.assertIn("含稅金額含小數", docs)
        self.assertIn("稅額四捨五入到整數元", docs)
        self.assertIn("含稅金額含小數", ui)
        self.assertIn("稅額仍四捨五入到整數元", core)
        self.assertNotIn("本文由 AI 協助生成", docs)


class OverflowQuantityR6Tests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_overflow_quantity_on_free_line_is_rejected(self):
        script = (
            "const C=require(%s);"
            "const o=C.vatOrder([{qty:'9'.repeat(310),price:'0'}]);"
            "const csv=C.vatOrderCsv(o);"
            "const huge=C.vatOrder([{qty:'9007199254740992',price:'1'}]);"
            "console.log(JSON.stringify({ok:o.ok,errors:o.errors||[],sum:o.sum||null,csv:csv,"
            "hugeOk:huge.ok,hugeErrors:huge.errors||[]}));"
        ) % json.dumps(str(TOOL_CORE))
        out = _node_eval(script)
        self.assertFalse(out["ok"], out)
        self.assertTrue(out["errors"])
        self.assertEqual(out["csv"], "")
        self.assertFalse(out["hugeOk"], out)
        blob = json.dumps(out)
        self.assertNotIn("NaN", blob)
        self.assertNotIn("Infinity", blob)

    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_normal_free_line_still_calculates(self):
        script = (
            "const C=require(%s);"
            "const o=C.vatOrder([{qty:'2',price:'0'}]);"
            "console.log(JSON.stringify({ok:o.ok,errors:o.errors||[],taxed:o.sum&&o.sum.taxed,gross:o.items&&o.items[0].gross}));"
        ) % json.dumps(str(TOOL_CORE))
        out = _node_eval(script)
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["gross"], 0)
        self.assertEqual(out["taxed"], 0)


class AssetImageHstsR6Tests(unittest.TestCase):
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

    def test_assets_image_responses_send_hsts_and_revalidate(self):
        self.assertEqual(serve.SITE_HSTS, HSTS)
        self.assertGreaterEqual(serve.STATIC_ETAG_GENERATION, 3)
        for path in ASSET_IMAGES:
            for url in (path, path + "?v=1"):
                resp = self.request("GET", url)
                self.assertEqual(resp["status"], 200, url)
                self.assertEqual(_header_values(resp, "Strict-Transport-Security"), [HSTS], url)
                cache = ",".join(_header_values(resp, "Cache-Control")).lower()
                if "?v=" in url:
                    self.assertIn("must-revalidate", cache, url)
                else:
                    self.assertIn("no-store", cache, url)
                self.assertNotIn("max-age=86400", cache, url)
                etag = _header_values(resp, "ETag")
                self.assertTrue(etag, url)
                self.assertIn(str(serve.STATIC_ETAG_GENERATION), etag[0], url)
                cached = self.request("GET", url, headers={"If-None-Match": etag[0]})
                self.assertEqual(cached["status"], 304, url)
                self.assertEqual(_header_values(cached, "Strict-Transport-Security"), [HSTS], url)

    def test_built_html_versions_asset_images(self):
        site = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
        version = str(site.get("asset_version", "1"))
        self.assertNotEqual(version, "22")
        home = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        self.assertIn("/assets/favicon.svg?v=%s" % version, home)
        self.assertNotIn("本文由 AI 協助生成", home)


if __name__ == "__main__":
    unittest.main()
