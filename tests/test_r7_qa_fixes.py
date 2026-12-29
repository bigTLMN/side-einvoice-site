#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第 7 輪 QA：覆寫列折扣基準、混合訂單進位、明細與合計同一基準、圖片 HSTS 快取。"""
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


class OverrideDiscountBasisR7Tests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_all_rows_override_still_honors_default_taxed_basis(self):
        script = (
            "const C=require(%s);"
            "function pack(o){return {ok:o.ok,errors:o.errors||[],basis:o.discountBasis,"
            "taxed:o.sum&&o.sum.taxed,untaxed:o.sum&&o.sum.untaxed,tax:o.sum&&o.sum.tax};}"
            "const one=[{name:'A',qty:'1',price:'300',tax:'untaxed'}];"
            "const two=[{name:'A',qty:'1',price:'300',tax:'untaxed'},{name:'B',qty:'1',price:'100',tax:'untaxed'}];"
            "console.log(JSON.stringify({"
            "onePlain:pack(C.vatOrder(one,{mode:'taxed',discountBasis:'taxed'})),"
            "oneDisc:pack(C.vatOrder(one,{mode:'taxed',discount:'105',discountBasis:'taxed'})),"
            "twoPlain:pack(C.vatOrder(two,{mode:'taxed',discountBasis:'taxed'})),"
            "twoDisc:pack(C.vatOrder(two,{mode:'taxed',discount:'105',discountBasis:'taxed'}))"
            "}));"
        ) % json.dumps(str(TOOL_CORE))
        out = _node_eval(script)
        self.assertTrue(out["onePlain"]["ok"], out["onePlain"])
        self.assertEqual(out["onePlain"]["taxed"], 31500)
        one = out["oneDisc"]
        self.assertTrue(one["ok"], one)
        self.assertEqual(one["basis"], "taxed")
        self.assertEqual(one["untaxed"], 20000)
        self.assertEqual(one["tax"], 1000)
        self.assertEqual(one["taxed"], 21000)
        self.assertTrue(out["twoPlain"]["ok"], out["twoPlain"])
        self.assertEqual(out["twoPlain"]["taxed"], 42000)
        two = out["twoDisc"]
        self.assertTrue(two["ok"], two)
        self.assertEqual(two["basis"], "taxed")
        self.assertEqual(two["taxed"], 31500)

    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_all_rows_override_still_honors_default_untaxed_basis(self):
        script = (
            "const C=require(%s);"
            "function pack(o){return {ok:o.ok,errors:o.errors||[],basis:o.discountBasis,"
            "taxed:o.sum&&o.sum.taxed,untaxed:o.sum&&o.sum.untaxed,tax:o.sum&&o.sum.tax};}"
            "const one=[{name:'A',qty:'1',price:'315',tax:'taxed'}];"
            "const two=[{name:'A',qty:'1',price:'315',tax:'taxed'},{name:'B',qty:'1',price:'105',tax:'taxed'}];"
            "console.log(JSON.stringify({"
            "onePlain:pack(C.vatOrder(one,{mode:'untaxed',discountBasis:'untaxed'})),"
            "oneDisc:pack(C.vatOrder(one,{mode:'untaxed',discount:'105',discountBasis:'untaxed'})),"
            "twoPlain:pack(C.vatOrder(two,{mode:'untaxed',discountBasis:'untaxed'})),"
            "twoDisc:pack(C.vatOrder(two,{mode:'untaxed',discount:'105',discountBasis:'untaxed'}))"
            "}));"
        ) % json.dumps(str(TOOL_CORE))
        out = _node_eval(script)
        self.assertTrue(out["onePlain"]["ok"], out["onePlain"])
        self.assertEqual(out["onePlain"]["untaxed"], 30000)
        one = out["oneDisc"]
        self.assertTrue(one["ok"], one)
        self.assertEqual(one["basis"], "untaxed")
        self.assertEqual(one["untaxed"], 19500)
        self.assertEqual(one["tax"], 1000)
        self.assertEqual(one["taxed"], 20500)
        self.assertTrue(out["twoPlain"]["ok"], out["twoPlain"])
        self.assertEqual(out["twoPlain"]["untaxed"], 40000)
        two = out["twoDisc"]
        self.assertTrue(two["ok"], two)
        self.assertEqual(two["basis"], "untaxed")
        self.assertEqual(two["untaxed"], 29500)


class MixedRoundingReconcileR7Tests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_mixed_taxed_discount_30_keeps_full_payable_reduction(self):
        script = (
            "const C=require(%s);"
            "const rows=%s;"
            "const start=C.vatOrder(rows,{mode:'taxed',discountBasis:'taxed'});"
            "const d29=C.vatOrder(rows,{mode:'taxed',discount:'29',discountBasis:'taxed',remainderTo:'last'});"
            "const d30=C.vatOrder(rows,{mode:'taxed',discount:'30',discountBasis:'taxed',remainderTo:'last'});"
            "console.log(JSON.stringify({"
            "start:start.sum.taxed,"
            "d29:{ok:d29.ok,taxed:d29.sum&&d29.sum.taxed,rows:d29.items&&d29.items.map(i=>i.taxed)},"
            "d30:{ok:d30.ok,taxed:d30.sum&&d30.sum.taxed,rows:d30.items&&d30.items.map(i=>i.taxed)}"
            "}));"
        ) % (json.dumps(str(TOOL_CORE)), MIXED_ROWS)
        out = _node_eval(script)
        self.assertEqual(out["start"], 83400)
        self.assertTrue(out["d29"]["ok"], out["d29"])
        self.assertTrue(out["d30"]["ok"], out["d30"])
        self.assertEqual(out["d29"]["taxed"], 80500)
        self.assertEqual(out["d30"]["taxed"], 80400)
        self.assertEqual(sum(out["d30"]["rows"]), 80400)

    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_mixed_discount_sweep_matches_selected_basis_total(self):
        script = (
            "const C=require(%s);"
            "const rows=%s;"
            "function sweep(basis, rem){"
            "  const start=C.vatOrder(rows,{mode:basis,discountBasis:basis});"
            "  const max=basis==='taxed'?start.sum.taxed:start.sum.untaxed;"
            "  const fails=[];"
            "  for(let d=0; d<=max/100; d++){"
            "    const o=C.vatOrder(rows,{mode:basis,discount:String(d),discountBasis:basis,remainderTo:rem});"
            "    if(!o.ok){ fails.push({d:d,err:o.errors}); continue; }"
            "    const got=basis==='taxed'?o.sum.taxed:o.sum.untaxed;"
            "    const actual=o.items.reduce((a,it)=>a+(basis==='taxed'?it.taxed:it.untaxed),0);"
            "    if(got!==max-d*100 || actual!==got) fails.push({d:d,got:got,expected:max-d*100});"
            "  }"
            "  return {max:max,fails:fails.slice(0,8),n:fails.length};"
            "}"
            "console.log(JSON.stringify({"
            "taxedLast:sweep('taxed','last'), taxedLargest:sweep('taxed','largest'),"
            "untaxedLast:sweep('untaxed','last'), untaxedLargest:sweep('untaxed','largest')"
            "}));"
        ) % (json.dumps(str(TOOL_CORE)), MIXED_ROWS)
        out = _node_eval(script)
        for key in ("taxedLast", "taxedLargest", "untaxedLast", "untaxedLargest"):
            self.assertEqual(out[key]["n"], 0, out[key])


class MixedDisplayBasisR7Tests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_mixed_detail_footer_and_csv_share_one_basis(self):
        script = (
            "const C=require(%s);"
            "const rows=%s;"
            "function pack(o){"
            "  return {ok:o.ok,errors:o.errors||[],basis:o.discountBasis,"
            "    gross:o.items.map(i=>i.grossBasis), share:o.items.map(i=>i.discountShareBasis),"
            "    net:o.items.map(i=>i.netBasis), localGross:o.items.map(i=>i.gross),"
            "    sum:o.sum, csv:o.ok?C.vatOrderCsv(o):''};"
            "}"
            "console.log(JSON.stringify({"
            "taxed:pack(C.vatOrder(rows,{mode:'taxed',discount:'105',discountBasis:'taxed',remainderTo:'last'})),"
            "untaxed:pack(C.vatOrder(rows,{mode:'untaxed',discount:'105',discountBasis:'untaxed',remainderTo:'last'}))"
            "}));"
        ) % (json.dumps(str(TOOL_CORE)), MIXED_ROWS)
        out = _node_eval(script)
        taxed = out["taxed"]
        self.assertTrue(taxed["ok"], taxed)
        self.assertEqual(taxed["basis"], "taxed")
        self.assertEqual(sum(taxed["gross"]), 83400)
        self.assertEqual(sum(taxed["share"]), 10500)
        self.assertEqual(sum(taxed["net"]), 72900)
        self.assertEqual(taxed["sum"]["gross"], 83400)
        self.assertEqual(taxed["sum"]["discount"], 10500)
        self.assertEqual(taxed["sum"]["net"], 72900)
        self.assertEqual(taxed["sum"]["gross"] - taxed["sum"]["discount"], taxed["sum"]["net"])
        self.assertEqual(taxed["sum"]["net"], taxed["sum"]["taxed"])
        for g, s, n in zip(taxed["gross"], taxed["share"], taxed["net"]):
            self.assertEqual(g - s, n)
        self._assert_csv_reconciles(taxed["csv"], 83400, 10500, 72900)

        untaxed = out["untaxed"]
        self.assertTrue(untaxed["ok"], untaxed)
        self.assertEqual(untaxed["basis"], "untaxed")
        self.assertEqual(sum(untaxed["gross"]), 79400)
        self.assertEqual(sum(untaxed["share"]), 10500)
        self.assertEqual(sum(untaxed["net"]), 68900)
        self.assertEqual(untaxed["sum"]["gross"], 79400)
        self.assertEqual(untaxed["sum"]["discount"], 10500)
        self.assertEqual(untaxed["sum"]["net"], 68900)
        self.assertEqual(untaxed["sum"]["gross"] - untaxed["sum"]["discount"], untaxed["sum"]["net"])
        self.assertEqual(untaxed["sum"]["net"], untaxed["sum"]["untaxed"])
        for g, s, n in zip(untaxed["gross"], untaxed["share"], untaxed["net"]):
            self.assertEqual(g - s, n)
        self._assert_csv_reconciles(untaxed["csv"], 79400, 10500, 68900)

    def _assert_csv_reconciles(self, csv_text, gross, discount, net):
        rows = _csv_rows(csv_text)
        header = rows[0]
        self.assertEqual(header[6], "金額")
        self.assertEqual(header[7], "分攤折扣")
        self.assertEqual(header[8], "折扣後金額")
        body = rows[1:-2]
        foot = rows[-2]
        self.assertEqual(foot[1], "逐筆四捨五入加總")

        def cents(cell):
            return int(round(float(cell) * 100))

        sum_g = sum(cents(r[6]) for r in body)
        sum_d = sum(cents(r[7]) for r in body)
        sum_n = sum(cents(r[8]) for r in body)
        self.assertEqual(sum_g, gross)
        self.assertEqual(sum_d, discount)
        self.assertEqual(sum_n, net)
        self.assertEqual(cents(foot[6]), gross)
        self.assertEqual(cents(foot[7]), discount)
        self.assertEqual(cents(foot[8]), net)
        self.assertEqual(cents(foot[6]) - cents(foot[7]), cents(foot[8]))
        self.assertEqual(sum(cents(r[9]) for r in body), cents(foot[9]))
        self.assertEqual(sum(cents(r[10]) for r in body), cents(foot[10]))
        self.assertEqual(sum(cents(r[11]) for r in body), cents(foot[11]))

    def test_ui_and_docs_use_labeled_discount_basis(self):
        ui = TOOL_UI.read_text(encoding="utf-8")
        pages = (ROOT / "sitekit" / "toolpages.py").read_text(encoding="utf-8")
        docs = (ROOT / "sitekit" / "tooldocs.py").read_text(encoding="utf-8")
        self.assertIn("grossBasis", ui)
        self.assertIn("discountShareBasis", ui)
        self.assertIn("netBasis", ui)
        self.assertNotIn("C.vatFmt(it.discountShare)", ui)
        self.assertIn("折扣基準", pages)
        self.assertIn("折扣基準", docs)
        self.assertNotIn("本文由 AI 協助生成", ui)
        self.assertNotIn("本文由 AI 協助生成", docs)


class AssetImageHstsR7Tests(unittest.TestCase):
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

    def test_bare_asset_images_revalidate_and_keep_include_subdomains(self):
        self.assertEqual(serve.SITE_HSTS, HSTS)
        self.assertGreaterEqual(serve.STATIC_ETAG_GENERATION, 4)
        for path in ASSET_IMAGES:
            resp = self.request("GET", path)
            self.assertEqual(resp["status"], 200, path)
            self.assertEqual(_header_values(resp, "Strict-Transport-Security"), [HSTS], path)
            cache = ",".join(_header_values(resp, "Cache-Control")).lower()
            self.assertIn("must-revalidate", cache, path)
            self.assertIn("max-age=0", cache, path)
            self.assertNotIn("max-age=86400", cache, path)
            cdn = ",".join(_header_values(resp, "CDN-Cache-Control")).lower()
            self.assertTrue(cdn, path)
            self.assertTrue("must-revalidate" in cdn or "no-cache" in cdn, path)
            etag = _header_values(resp, "ETag")
            self.assertTrue(etag, path)
            self.assertIn(str(serve.STATIC_ETAG_GENERATION), etag[0], path)
            cached = self.request("GET", path, headers={"If-None-Match": etag[0]})
            self.assertEqual(cached["status"], 304, path)
            self.assertEqual(_header_values(cached, "Strict-Transport-Security"), [HSTS], path)

    def test_built_assets_keep_red_line_clear(self):
        home = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("本文由 AI 協助生成", home)
        site = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
        self.assertNotEqual(str(site.get("asset_version", "1")), "23")


if __name__ == "__main__":
    unittest.main()
