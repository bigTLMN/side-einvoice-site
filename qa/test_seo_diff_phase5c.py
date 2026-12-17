#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SEO wrapper 自測：以暫存 old/new public 驗證 WARN／FAIL 判定。

案例：
1. 合法 description／og:description 變更 → WARN（EXIT 0）
2. title 變更 → FAIL（非零）
3. canonical 變更 → FAIL
4. sitemap 少一個舊 URL → FAIL
5. sitemap 多一個非預期 URL → FAIL
6. sitemap 恰好多三個新工具 → WARN（EXIT 0）
"""
from __future__ import annotations

import contextlib
import io
import unittest
from unittest.mock import patch
from xml.sax.saxutils import escape
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from qa import seo_diff_phase5c as seo
WRAPPER = ROOT / "qa" / "seo_diff_phase5c.py"
HOST = "https://einvoice.tmfdesk.com"

BASE_URLS = [
    "/",
    "/articles/",
    "/tools/",
    "/about/",
    "/services/",
]


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def page_html(
    *,
    title: str = "Tools",
    description: str = "desc-old",
    og_description: str | None = None,
    canonical: str = f"{HOST}/tools/",
    og_url: str = f"{HOST}/tools/",
    lang: str = "zh-Hant",
    robots: str | None = None,
) -> str:
    og_desc = og_description if og_description is not None else description
    robots_tag = f'<meta name="robots" content="{robots}">' if robots else ""
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<title>{title}</title>
<meta name="description" content="{description}">
<link rel="canonical" href="{canonical}">
<meta property="og:description" content="{og_desc}">
<meta property="og:url" content="{og_url}">
<meta name="twitter:description" content="{og_desc}">
{robots_tag}
<link rel="alternate" type="application/rss+xml" href="{HOST}/feed.xml">
</head>
<body><h1>{title}</h1><main><p>body</p></main></body>
</html>
"""


def sitemap_xml(paths: list[str]) -> str:
    locs = "\n".join(f"  <url><loc>{escape(p if p.startswith(('https://', 'http://')) else HOST+p)}</loc></url>" for p in paths)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{locs}\n</urlset>\n'


def seed_site(root: Path, *, tools_html: str, urls: list[str], extra_files: dict[str, str] | None = None) -> None:
    write(root / "index.html", page_html(title="Home", description="home", canonical=f"{HOST}/"))
    write(root / "articles" / "index.html", page_html(title="Articles", description="articles", canonical=f"{HOST}/articles/"))
    write(root / "about" / "index.html", page_html(title="About", description="about", canonical=f"{HOST}/about/"))
    write(root / "services" / "index.html", page_html(title="Services", description="services", canonical=f"{HOST}/services/"))
    write(root / "tools" / "index.html", tools_html)
    write(root / "robots.txt", "User-agent: *\nAllow: /\n")
    write(root / "feed.xml", '<?xml version="1.0"?><rss><channel><title>t</title></channel></rss>\n')
    write(root / "sitemap.xml", sitemap_xml(urls))
    if extra_files:
        for rel, body in extra_files.items():
            write(root / rel, body)


def run_wrapper(old: Path, new: Path) -> tuple[int, str]:
    r = subprocess.run(
        [sys.executable, str(WRAPPER), str(old), str(new)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return r.returncode, (r.stdout or "") + (r.stderr or "")


NEW_URLS = sorted(seo.EXPECTED_NEW_TOOL_URLS)
NEW_FILES = {
    "tools/api-error-codes/index.html": page_html(title="API"),
    "tools/json-formatter/index.html": page_html(title="JSON"),
    "tools/url-encode-decode/index.html": page_html(title="URL"),
    "data/api-error-codes.json": "[]",
}


def final_failures(out: str) -> list[str]:
    """Read only the wrapper verdict, not the preceding raw SEO FAIL."""
    lines = out.splitlines()
    start = lines.index("== PHASE5C_REAL_FAIL") + 1
    # The actual footer is unindented; failure messages may contain its name.
    end = next((i for i in range(start, len(lines))
                if lines[i].startswith("EXPECTED_NEW_PATHS ")), None)
    if end is None:
        raise AssertionError("Missing EXPECTED_NEW_PATHS footer")
    return [line.strip() for line in lines[start:end] if line.strip() and line.strip() != "無"]


class FixtureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="seo5c-")
        self.addCleanup(self.tmp.cleanup)
        self.old = Path(self.tmp.name) / "old"
        self.new = Path(self.tmp.name) / "new"
        seed_site(self.old, tools_html=page_html(), urls=list(BASE_URLS))
        self.seed_new()

    def seed_new(self, html=None, urls=None, extra=None):
        files = dict(NEW_FILES)
        if extra:
            files.update(extra)
        seed_site(self.new, tools_html=html or page_html(),
                  urls=urls if urls is not None else list(BASE_URLS) + NEW_URLS,
                  extra_files=files)


class UnitTests(FixtureTests):
    """Pure stdlib tests; also usable without the upstream BeautifulSoup dependency."""
    def check_sitemap(self, expected, markers=()):
        status, messages = seo.classify_sitemap(str(self.old), str(self.new))
        self.assertEqual(status, expected)
        for marker in markers:
            self.assertIn(marker, "\n".join(messages))

    def test_exact_union(self):
        self.check_sitemap("warn")

    def test_zero_new_urls(self):
        self.seed_new(urls=list(BASE_URLS))
        self.check_sitemap("fail", ["新增工具 URL 不完整"])

    def test_partial_new_urls(self):
        for count in (1, 2):
            with self.subTest(count=count):
                self.seed_new(urls=list(BASE_URLS)+NEW_URLS[:count])
                self.check_sitemap("fail", ["新增工具 URL 不完整"])

    def test_foreign_origin(self):
        self.seed_new(urls=["https://example.invalid/articles/" if p == "/articles/" else p
                            for p in BASE_URLS]+NEW_URLS)
        self.check_sitemap("fail", ["缺少舊站 URL", "非預期新增 URL"])

    def test_wrong_scheme(self):
        self.seed_new(urls=["http://einvoice.tmfdesk.com/articles/" if p == "/articles/" else p
                            for p in BASE_URLS]+NEW_URLS)
        self.check_sitemap("fail", ["缺少舊站 URL", "非預期新增 URL"])

    def test_wrong_host_for_new_tool(self):
        self.seed_new(urls=list(BASE_URLS)+NEW_URLS[1:]+[NEW_URLS[0].replace(HOST, "https://example.invalid")])
        self.check_sitemap("fail", ["新增工具 URL 不完整", "非預期新增 URL"])

    def test_bad_xml(self):
        write(self.new / "sitemap.xml", "<urlset><url>")
        self.check_sitemap("fail", ["XML 無法解析"])

    def check_upstream_failure(self, returncode, stdout, stderr=""):
        with patch.object(seo.subprocess, "run", return_value=subprocess.CompletedProcess(
                ["seo_diff.py"], returncode, stdout, stderr)):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
                code = seo.main([str(self.old), str(self.new)])
        self.assertNotEqual(code, 0)
        self.assertTrue(any("原始 SEO 檢查未產生有效結果" in x for x in final_failures(buf.getvalue())))
        self.assertIn("PHASE5C_RESULT FAIL", buf.getvalue())

    def test_upstream_crash(self):
        self.check_upstream_failure(2, "", "simulated traceback")

    def test_upstream_missing_sections(self):
        self.check_upstream_failure(0, "OK\n")

    def test_upstream_missing_fail_block(self):
        self.check_upstream_failure(1, "== PASS\n  check\n== WARN（非破壞性，需人工確認）\n== FAIL\n")

    def test_upstream_exit_mismatch(self):
        self.check_upstream_failure(1, "== PASS\n  check\n== WARN（非破壞性，需人工確認）\n== FAIL\n  無\n")

    def check_expected_raw_diff(self, diff, success, reason):
        # Deliberately stub only the upstream process; the actual wrapper,
        # meta classifier, sitemap and file validation all execute.
        stdout = ("== PASS\n  original check\n"
                  "== WARN（非破壞性，需人工確認）\n"
                  "== FAIL\n  tools/index.html meta 不同：" + repr(diff) + "\n"
                  "  sitemap.xml URL 清單：不同\n")
        with patch.object(seo.subprocess, "run", return_value=subprocess.CompletedProcess(
                ["seo_diff.py"], 1, stdout, "")):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = seo.main([str(self.old), str(self.new)])
        out = buf.getvalue()
        self.assertEqual(code == 0, success, out)
        if success:
            self.assertEqual(final_failures(out), [])
            self.assertIn(reason, out.split("== PHASE5C_EXPECTED_WARN", 1)[1].split("== PHASE5C_REAL_FAIL")[0])
        else:
            self.assertEqual(len(final_failures(out)), 1, out)
            self.assertIn(reason, final_failures(out)[0])

    def test_description_raw_diff(self):
        self.check_expected_raw_diff({"description": ("old", "new"), "og:description": ("old", "new")},
                                     True, "僅 description 系列變更")

    def test_title_raw_diff(self):
        self.check_expected_raw_diff({"title": ("old", "new")}, False, "非允許 meta key 變更：['title']")

    def test_canonical_raw_diff(self):
        self.check_expected_raw_diff({"canonical": ("old", "new")}, False, "非允許 meta key 變更：['canonical']")

    def test_unexpected_added_asset(self):
        self.seed_new(extra={"assets/unexpected.js": "unexpected"})
        self.assertIn("assets/unexpected.js", seo.list_added_files(str(self.old), str(self.new)))


class IntegrationTests(FixtureTests):
    """Run the actual original seo_diff.py through the wrapper (requires bs4)."""
    def check(self, success, expected_reasons=(), warn=None):
        code, out = run_wrapper(self.old, self.new)
        self.assertEqual(code == 0, success, out)
        self.assertIn("PHASE5C_RESULT " + ("PASS" if success else "FAIL"), out)
        reasons = final_failures(out)
        if success:
            self.assertEqual(reasons, [], out)
        else:
            # All physical tool pages/data exist, so a negative result must be
            # explained only by the case's expected reason(s).
            self.assertEqual(len(reasons), len(expected_reasons), out)
            for reason in expected_reasons:
                self.assertTrue(any(reason in line for line in reasons), out)
        if warn:
            section = out.split("== PHASE5C_EXPECTED_WARN", 1)[1].split("== PHASE5C_REAL_FAIL", 1)[0]
            self.assertIn(warn, section, out)

    def test_description(self):
        self.seed_new(html=page_html(description="new tools"))
        self.check(True, warn="僅 description 系列變更")

    def test_title(self):
        self.seed_new(html=page_html(title="Tools CHANGED"))
        self.check(False, ["非允許 meta key 變更：['title']"])

    def test_canonical(self):
        self.seed_new(html=page_html(canonical=f"{HOST}/tools/wrong/"))
        self.check(False, ["非允許 meta key 變更：['canonical']"])

    def test_missing_old(self):
        self.seed_new(urls=[p for p in BASE_URLS if p != "/services/"]+NEW_URLS)
        self.check(False, ["缺少舊站 URL"])

    def test_unexpected_url(self):
        self.seed_new(urls=list(BASE_URLS)+NEW_URLS+["/tools/unexpected/"])
        self.check(False, ["非預期新增 URL"])

    def test_three_tools(self):
        self.check(True, warn="預期新增三工具 URL")

    def test_unexpected_file(self):
        self.seed_new(extra={"unapproved.html": page_html()})
        self.check(False, ["新增檔案超出 EXPECTED_NEW_PATHS"])

    def test_no_new_urls(self):
        self.seed_new(urls=list(BASE_URLS))
        self.check(False, ["新增工具 URL 不完整"])

    def test_two_new_urls(self):
        self.seed_new(urls=list(BASE_URLS)+NEW_URLS[:2])
        self.check(False, ["新增工具 URL 不完整"])

    def test_wrong_origin(self):
        self.seed_new(urls=["https://example.invalid/articles/" if p == "/articles/" else p
                            for p in BASE_URLS]+NEW_URLS)
        self.check(False, ["缺少舊站 URL", "非預期新增 URL"])

    def test_wrong_scheme(self):
        self.seed_new(urls=["http://einvoice.tmfdesk.com/articles/" if p == "/articles/" else p
                            for p in BASE_URLS]+NEW_URLS)
        self.check(False, ["缺少舊站 URL", "非預期新增 URL"])


def main() -> int:
    # The full runner must execute both groups. A missing dependency fails
    # integration tests; it is never allowed to silently skip them.
    suite = unittest.TestSuite()
    for group in (UnitTests, IntegrationTests):
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(group))

    class Result(unittest.TextTestResult):
        def addSuccess(self, test):
            super().addSuccess(test)
            print("RESULT PASS", test.id())

        def addFailure(self, test, err):
            super().addFailure(test, err)
            print("RESULT FAIL", test.id())

        def addError(self, test, err):
            super().addError(test, err)
            print("RESULT FAIL", test.id())

    result = unittest.TextTestRunner(verbosity=1, resultclass=Result).run(suite)
    failed = len(result.failures) + len(result.errors) + len(result.skipped)
    print("TOTAL", result.testsRun, "PASS", result.testsRun - failed, "FAIL", failed)
    return 1 if failed or not result.testsRun else 0


if __name__ == "__main__":
    sys.exit(main())
