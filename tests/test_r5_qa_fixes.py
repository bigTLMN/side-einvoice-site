#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第 5 輪 QA：整單折扣分攤、含稅小數稅額、首頁 skip 焦點、圖片 HSTS。"""
from __future__ import annotations

import json
import re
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

IMAGE_PATHS = (
    "/og.png",
    "/favicon.ico",
    "/assets/favicon.svg",
    "/icon-192.png",
    "/icon-512.png",
    "/apple-touch-icon.png",
    "/apple-touch-icon.png?v=1",
    "/assets/apple-touch-icon.png",
    "/assets/icon-192.png",
    "/assets/icon-512.png",
)
HSTS = "max-age=31536000; includeSubDomains"
TOOL_CORE = ROOT / "static" / "tool-core.js"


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


class VatAllocationAndTaxR5Tests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_three_one_dollar_lines_keep_two_dollar_discount(self):
        script = (
            "const C=require(%s);"
            "function run(rem){"
            "  const o=C.vatOrder([{price:'1'},{price:'1'},{price:'1'}],{discount:'2',remainderTo:rem});"
            "  return {ok:o.ok,errors:o.errors,discount:o.discount,sumDiscount:o.sum&&o.sum.discount,"
            "          sumNet:o.sum&&o.sum.net,shares:o.items&&o.items.map(i=>i.discountShare),"
            "          basis:o.items&&o.items.map(i=>i.discountShareBasis),redistributed:!!o.remainderRedistributed};"
            "}"
            "console.log(JSON.stringify({last:run('last'),largest:run('largest')}));"
        ) % json.dumps(str(TOOL_CORE))
        out = _node_eval(script)
        for key in ("last", "largest"):
            row = out[key]
            self.assertTrue(row["ok"], row)
            self.assertEqual(row["discount"], 200, key)
            self.assertEqual(row["sumDiscount"], 200, key)
            self.assertEqual(row["sumNet"], 100, key)
            self.assertEqual(sum(row["shares"]), 200, key)
            self.assertEqual(sum(row["basis"]), 200, key)
            self.assertTrue(all(s <= 100 for s in row["shares"]), row)
            self.assertTrue(row["redistributed"], row)

    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_unallocatable_discount_is_rejected(self):
        script = (
            "const C=require(%s);"
            "const o=C.vatOrder([{price:'0.40'},{price:'0.40'},{price:'0.40'}],{discount:'1'});"
            "console.log(JSON.stringify({ok:o.ok,errors:o.errors||[]}));"
        ) % json.dumps(str(TOOL_CORE))
        out = _node_eval(script)
        self.assertFalse(out["ok"])
        self.assertTrue(out["errors"])
        self.assertTrue(any("分攤" in msg for msg in out["errors"]), out["errors"])

    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_fractional_taxed_amount_keeps_nonnegative_tax(self):
        script = (
            "const C=require(%s);"
            "function pack(r){return {ok:r.ok,untaxed:r.untaxed,tax:r.tax,taxed:r.taxed};}"
            "const single=C.vatSingle('0.60','taxed');"
            "const allow=C.vatAllowance('0.60','taxed');"
            "const order=C.vatOrder([{price:'0.60',tax:'taxed'}],{mode:'taxed'});"
            "const whole=C.vatSingle('100','taxed');"
            "console.log(JSON.stringify({single:pack(single),allow:pack(allow),"
            "order:order.ok?{ok:true,untaxed:order.items[0].untaxed,tax:order.items[0].tax,taxed:order.items[0].taxed}: {ok:false,errors:order.errors},"
            "whole:pack(whole)}));"
        ) % json.dumps(str(TOOL_CORE))
        out = _node_eval(script)
        for key in ("single", "allow", "order"):
            row = out[key]
            self.assertTrue(row["ok"], row)
            self.assertGreaterEqual(row["untaxed"], 0, key)
            self.assertGreaterEqual(row["tax"], 0, key)
            self.assertEqual(row["untaxed"] + row["tax"], row["taxed"], key)
            self.assertEqual(row["taxed"], 60, key)
        self.assertEqual(out["whole"]["untaxed"], 9500)
        self.assertEqual(out["whole"]["tax"], 500)
        self.assertEqual(out["whole"]["untaxed"] + out["whole"]["tax"], 10000)

    def test_vat_docs_describe_fractional_taxed_split(self):
        docs = (ROOT / "sitekit" / "tooldocs.py").read_text(encoding="utf-8")
        ui = (ROOT / "static" / "tool-ui.js").read_text(encoding="utf-8")
        self.assertIn("含稅金額含小數", docs)
        self.assertIn("含稅金額含小數", ui)


class SkipFocusR5Tests(unittest.TestCase):
    def test_homepage_skip_targets_compact_heading(self):
        home_src = (ROOT / "content" / "pages" / "home.html").read_text(encoding="utf-8")
        build = (ROOT / "build.py").read_text(encoding="utf-8")
        css = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
        self.assertIn('id="main-title"', home_src)
        self.assertIn('tabindex="-1"', home_src)
        self.assertIn("#main-title", build)
        self.assertRegex(css, r"#main-title:focus(?:-visible)?\{[^}]*outline:\s*2px solid")
        self.assertIn("scroll-margin-top", css)

    def test_built_homepage_skip_link_points_to_heading(self):
        home = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="#main-title"', home)
        self.assertIn('id="main-title"', home)
        self.assertRegex(home, r'<h1[^>]*id="main-title"[^>]*tabindex="-1"|<h1[^>]*tabindex="-1"[^>]*id="main-title"')
        self.assertNotIn("本文由 AI 協助生成", home)


class ImageHstsR5Tests(unittest.TestCase):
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

    def test_image_responses_send_hsts_include_subdomains(self):
        self.assertEqual(serve.SITE_HSTS, HSTS)
        for path in IMAGE_PATHS:
            resp = self.request("GET", path)
            self.assertEqual(resp["status"], 200, path)
            self.assertEqual(_header_values(resp, "Strict-Transport-Security"), [HSTS], path)
            etag = _header_values(resp, "ETag")
            self.assertTrue(etag, path)
            cached = self.request("GET", path, headers={"If-None-Match": etag[0]})
            self.assertEqual(cached["status"], 304, path)
            self.assertEqual(_header_values(cached, "Strict-Transport-Security"), [HSTS], path)

    def test_etag_generation_refreshes_cached_image_headers(self):
        etag = serve.weak_etag(type("S", (), {"st_size": 10, "st_mtime": 1, "st_mtime_ns": 100})())
        self.assertRegex(etag, r'^W/"\d+-\d+-\d+"$')
        self.assertIn(str(serve.STATIC_ETAG_GENERATION), etag)

    def test_html_versions_unversioned_image_urls(self):
        build = (ROOT / "build.py").read_text(encoding="utf-8")
        home = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        manifest = (ROOT / "public" / "site.webmanifest").read_text(encoding="utf-8")
        self.assertIn("{imgq}", build)
        self.assertIn("/og.png?v=", home)
        self.assertIn("/favicon.ico?v=", home)
        self.assertIn("/icon-192.png?v=", manifest)
        self.assertNotIn("本文由 AI 協助生成", home)


if __name__ == "__main__":
    unittest.main()
