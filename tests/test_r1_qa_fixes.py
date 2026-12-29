#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第 1 輪 QA：登入提示、搜尋溢出、試算千分位、JSON 警告、頁首短站名、隱私觸控區。"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import serve  # noqa: E402


LOGIN_HTML = """<!DOCTYPE html>
<html lang="zh-Hant-TW"><body data-tmf-member-page="login">
<section class="tmf-m-card">
<h1>登入會員</h1>
<p class="tmf-m-hint" role="status">測試期間可使用 admin / admin 登入。</p>
<form class="tmf-m-form" data-tmf-form="login"></form>
</section>
</body></html>
""".encode("utf-8")


class MemberLoginHintTests(unittest.TestCase):
    def test_strip_login_hint_removes_demo_credentials(self):
        headers = [("Content-Type", "text/html; charset=utf-8")]
        out = serve.strip_public_member_test_hints("/member/login", headers, LOGIN_HTML)
        text = out.decode("utf-8")
        self.assertNotIn("admin / admin", text)
        self.assertNotIn("測試期間可使用", text)
        self.assertIn("登入會員", text)
        self.assertIn('data-tmf-form="login"', text)

    def test_strip_leaves_unrelated_html_alone(self):
        body = "<html><body><h1>登入會員</h1></body></html>".encode("utf-8")
        headers = [("Content-Type", "text/html; charset=utf-8")]
        self.assertEqual(serve.strip_public_member_test_hints("/member/login", headers, body), body)

    def test_repo_has_no_demo_login_hint(self):
        needles = ("admin / admin", "測試期間可使用", "admin/admin")
        skip = {".git", "public", "node_modules", "__pycache__", "tests"}
        hits = []
        for path in ROOT.rglob("*"):
            if any(part in skip for part in path.parts):
                continue
            if not path.is_file() or path.suffix.lower() not in {".py", ".js", ".html", ".css", ".json", ".md", ".txt"}:
                continue
            if path.name.startswith("test_r1_qa_fixes"):
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for needle in needles:
                if needle in text:
                    # serve.py 以相同字樣比對並剝除上游提示，本身不可再寫出帳密。
                    if path.name == "serve.py" and needle == "測試期間可使用":
                        continue
                    hits.append("%s:%s" % (path.relative_to(ROOT), needle))
        self.assertEqual(hits, [])
        serve_src = (ROOT / "serve.py").read_text(encoding="utf-8")
        self.assertNotIn("admin / admin", serve_src)
        self.assertNotIn("admin/admin", serve_src)


class SearchOverflowTests(unittest.TestCase):
    def test_empty_search_summarizes_and_wraps_long_query(self):
        app = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
        css = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
        self.assertRegex(app, r"sd-empty")
        self.assertTrue(
            "summarizeQuery" in app or "slice(0" in app,
            "empty search should shorten very long queries",
        )
        empty_rule = re.search(r"\.sd-empty\{[^}]+\}", css)
        self.assertIsNotNone(empty_rule)
        body = empty_rule.group(0).replace(" ", "")
        self.assertTrue(
            "overflow-wrap:anywhere" in body or "word-break:break-word" in body or "overflow-wrap:break-word" in body,
            body,
        )


class CalculatorGroupingTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_fee_volume_rejects_misplaced_commas(self):
        script = (
            "const fc=require(%s);"
            "console.log(JSON.stringify({"
            "ok:fc.parseVolume('1,000'),plain:fc.parseVolume('1000'),"
            "bad:fc.parseVolume('1,2,3'),bad2:fc.parseVolume('12,34')"
            "}));"
        ) % json.dumps(str(ROOT / "static" / "fee-calculator.js"))
        out = json.loads(subprocess.run(["node", "-e", script], check=True, capture_output=True, text=True).stdout)
        self.assertEqual(out["ok"], 1000)
        self.assertEqual(out["plain"], 1000)
        self.assertIsNone(out["bad"])
        self.assertIsNone(out["bad2"])

    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_gateway_amount_rejects_misplaced_commas(self):
        script = (
            "const g=require(%s);"
            "console.log(JSON.stringify({"
            "ok:g.parseNumber('1,000'),plain:g.parseNumber('1000'),"
            "bad:g.parseNumber('1,2,3'),dec:g.parseNumber('1,000.50')"
            "}));"
        ) % json.dumps(str(ROOT / "static" / "gateway-compare.js"))
        out = json.loads(subprocess.run(["node", "-e", script], check=True, capture_output=True, text=True).stdout)
        self.assertEqual(out["ok"], 1000)
        self.assertEqual(out["plain"], 1000)
        self.assertIsNone(out["bad"])
        self.assertEqual(out["dec"], 1000.5)

    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_vat_amount_rejects_misplaced_commas(self):
        script = (
            "const C=require(%s);"
            "const ok=C.vatParseAmount('1,000','amount');"
            "const bad=C.vatParseAmount('1,2,3','amount');"
            "const plain=C.vatParseAmount('123','amount');"
            "console.log(JSON.stringify({ok:ok,bad:bad,plain:plain}));"
        ) % json.dumps(str(ROOT / "static" / "tool-core.js"))
        out = json.loads(subprocess.run(["node", "-e", script], check=True, capture_output=True, text=True).stdout)
        self.assertTrue(out["ok"]["ok"])
        self.assertEqual(out["ok"]["cents"], 100000)
        self.assertTrue(out["plain"]["ok"])
        self.assertFalse(out["bad"]["ok"])


class JsonWarningCopyTests(unittest.TestCase):
    def test_lossy_warning_is_user_facing(self):
        ui = (ROOT / "static" / "tool-ui.js").read_text(encoding="utf-8")
        docs = (ROOT / "sitekit" / "tooldocs.py").read_text(encoding="utf-8")
        self.assertNotIn("請勿宣稱對所有語言完全無損", ui)
        self.assertNotIn("請勿宣稱結果對所有語言都絕對無損", docs)
        self.assertIn("識別碼", ui)
        self.assertRegex(ui, r"字串")
        self.assertRegex(ui, r"下游|其他程式|解析")


class MobileBrandAndTouchTests(unittest.TestCase):
    def test_header_has_complete_short_brand(self):
        build = (ROOT / "build.py").read_text(encoding="utf-8")
        css = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
        self.assertIn("brand-name-short", build)
        self.assertIn("發票筆記", build)
        mobile = css[css.find("@media (max-width:640px)") :]
        self.assertIn("brand-name-short", mobile)
        self.assertNotRegex(
            mobile,
            r"\.brand-name\{[^}]*text-overflow\s*:\s*ellipsis",
        )

    def test_privacy_summary_meets_touch_target(self):
        css = (ROOT / "static" / "tools.css").read_text(encoding="utf-8")
        rule = re.search(r"\.tk-privacy-more summary\{[^}]+\}", css)
        self.assertIsNotNone(rule)
        body = rule.group(0).replace(" ", "")
        self.assertTrue("min-height:44px" in body or "min-height:44" in body, body)
        self.assertTrue("padding" in body, body)


if __name__ == "__main__":
    unittest.main()
