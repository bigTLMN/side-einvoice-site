#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Phase 5C SEO 回歸：執行 seo_diff.py，並把「預期的新工具變更」從 FAIL 改列為 WARN。

收緊規則（P1-1）：
- tools/index.html：只允許 description／og:description／twitter:description 差異降為 WARN；
  title、canonical、robots、og:url、lang、rss 等其他 meta key 一律維持 FAIL。
- sitemap：直接解析兩邊 sitemap.xml；新站 URL 集合必須 = 舊站 ∪ 三個新工具 URL；
  舊 URL 缺少 → FAIL；出現三個以外的新增 → FAIL。
- EXPECTED_NEW_PATHS：新增檔案只能是這些路徑（相對 public），否則 FAIL。
"""
from __future__ import annotations

import ast
import os
import xml.etree.ElementTree as ET
from urllib.parse import urlsplit
import subprocess
import sys
from pathlib import Path

SITE_ORIGIN = "https://einvoice.tmfdesk.com"
EXPECTED_NEW_TOOL_URLS = frozenset({
    SITE_ORIGIN + "/tools/api-error-codes/",
    SITE_ORIGIN + "/tools/json-formatter/",
    SITE_ORIGIN + "/tools/url-encode-decode/",
})

EXPECTED_NEW_PATHS = frozenset({
    "tools/api-error-codes/index.html",
    "tools/json-formatter/index.html",
    "tools/url-encode-decode/index.html",
    "data/api-error-codes.json",
})

ALLOWED_TOOLS_META_KEYS = frozenset({
    "description",
    "og:description",
    "twitter:description",
})

TOOLS_META_PREFIXES = (
    "tools\\index.html meta 不同：",
    "tools/index.html meta 不同：",
)

SITEMAP_FAIL_PREFIX = "sitemap.xml URL 清單："


def parse_sitemap_urls(public_root: str) -> set[str]:
    """Parse XML, retaining the entire absolute URL (including scheme/host)."""
    path = Path(public_root) / "sitemap.xml"
    root = ET.parse(path).getroot()
    if root.tag == "{http://www.sitemaps.org/schemas/sitemap/0.9}urlset":
        prefix = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    elif root.tag == "urlset":
        prefix = ""
    else:
        raise ValueError("unexpected sitemap XML root")
    urls = set()
    for entry in root:
        if entry.tag != prefix + "url":
            raise ValueError("unexpected sitemap URL entry")
        locs = entry.findall(prefix + "loc")
        if len(locs) != 1 or not locs[0].text or len(locs[0]):
            raise ValueError("sitemap URL entry must contain one loc")
        url = locs[0].text.strip()
        parts = urlsplit(url)
        if parts.scheme not in {"http", "https"} or not parts.netloc or any(c.isspace() for c in url):
            raise ValueError("invalid absolute sitemap URL: " + url)
        urls.add(url)
    if not urls:
        raise ValueError("empty sitemap URL set")
    return urls


def classify_sitemap(old_public: str, new_public: str) -> tuple[str, list[str]]:
    """Require exact full URL union, even if none of the new URLs were added."""
    try:
        old_urls = parse_sitemap_urls(old_public)
        new_urls = parse_sitemap_urls(new_public)
    except (OSError, ET.ParseError, ValueError) as exc:
        return "fail", ["sitemap XML 無法解析：" + str(exc)]
    required = old_urls | EXPECTED_NEW_TOOL_URLS
    missing_old = sorted(old_urls - new_urls)
    missing_tools = sorted(EXPECTED_NEW_TOOL_URLS - new_urls)
    unexpected = sorted(new_urls - required)
    msgs = []
    if missing_old:
        msgs.append("sitemap 缺少舊站 URL：%s" % missing_old)
    if missing_tools:
        msgs.append("sitemap 新增工具 URL 不完整：%s" % missing_tools)
    if unexpected:
        msgs.append("sitemap 出現非預期新增 URL：%s" % unexpected)
    if new_urls != required:
        return "fail", msgs
    return "warn", ["sitemap 預期新增三工具 URL：%s" % sorted(EXPECTED_NEW_TOOL_URLS)]


def parse_meta_diff_keys(fail_line: str) -> set[str] | None:
    """從 seo_diff 的 meta FAIL 行解析實際不同的 key。失敗回傳 None。"""
    idx = fail_line.find("meta 不同：")
    if idx < 0:
        return None
    payload = fail_line[idx + len("meta 不同："):].strip()
    try:
        diff = ast.literal_eval(payload)
    except (SyntaxError, ValueError):
        return None
    if not isinstance(diff, dict) or not diff or not all(isinstance(k, str) for k in diff):
        return None
    return set(diff.keys())


def is_tools_index_meta_line(line: str) -> bool:
    return any(line.startswith(p) for p in TOOLS_META_PREFIXES)


def classify_tools_meta(fail_line: str) -> tuple[str, str]:
    """回傳 (status, reason)。status ∈ {warn, fail}。"""
    keys = parse_meta_diff_keys(fail_line)
    if keys is None:
        return "fail", "無法解析 meta 差異 key：" + fail_line
    disallowed = sorted(keys - ALLOWED_TOOLS_META_KEYS)
    if disallowed:
        return "fail", "tools/index.html 非允許 meta key 變更：%s（全部 keys=%s）" % (
            disallowed, sorted(keys)
        )
    return "warn", "tools/index.html 僅 description 系列變更：%s" % sorted(keys)


def list_added_files(old_public: str, new_public: str) -> set[str]:
    def walk(root: str) -> set[str]:
        out = set()
        for dp, _, fs in os.walk(root):
            for f in fs:
                p = os.path.relpath(os.path.join(dp, f), root).replace("\\", "/")
                out.add(p)
        return out
    return walk(new_public) - walk(old_public)


def extract_fail_lines(out: str, returncode: int, stderr: str = "") -> list[str]:
    """Only deliberate, complete seo_diff.py exit 0/1 results may be classified.

    A traceback, missing/truncated result block, or inconsistent exit is a
    wrapper failure, not an expected SEO difference.
    """
    if returncode not in (0, 1) or stderr.strip():
        raise ValueError("原始 SEO 檢查異常 (exit=%s)" % returncode)
    lines = out.splitlines()
    headers = [i for i, line in enumerate(lines) if line.startswith("== ")]
    expected_headers = ["== PASS", "== WARN（非破壞性，需人工確認）", "== FAIL"]
    if [lines[i] for i in headers] != expected_headers or headers[0] != 0:
        raise ValueError("原始 SEO 結果區塊缺少或格式錯誤")
    if not any(line.strip() for line in lines[headers[0]+1:headers[1]]):
        raise ValueError("原始 SEO PASS 區塊缺少")
    raw = [line for line in lines[headers[2]+1:] if line.strip()]
    if not raw or any(not line.startswith("  ") for line in raw):
        raise ValueError("原始 SEO FAIL 區塊缺少或不完整")
    fails = [line.strip() for line in raw]
    if fails == ["無"]:
        fails = []
    elif "無" in fails:
        raise ValueError("原始 SEO FAIL 區塊矛盾")
    if bool(fails) != (returncode == 1):
        raise ValueError("原始 SEO EXIT 與 FAIL 區塊不一致")
    return fails


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) < 2:
        print("usage: python qa/seo_diff_phase5c.py OLD_PUBLIC NEW_PUBLIC")
        return 2
    old, new = argv[0], argv[1]
    if not os.path.isdir(old) or not os.path.isdir(new):
        print("OLD_PUBLIC 或 NEW_PUBLIC 不存在")
        return 2

    kept: list[str] = []
    expected: list[str] = []
    fails: list[str] = []
    try:
        r = subprocess.run(
            [sys.executable, str(Path(__file__).with_name("seo_diff.py")), old, new],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="strict",
        )
        print(r.stdout or "", end="")
        if r.stderr:
            print(r.stderr, end="", file=sys.stderr)
        fails = extract_fail_lines(r.stdout or "", r.returncode, r.stderr or "")
    except (OSError, UnicodeError, ValueError) as exc:
        kept.append("原始 SEO 檢查未產生有效結果：" + str(exc))

    # 1) sitemap：直接讀檔，不依賴訊息字串格式
    sm_status, sm_msgs = classify_sitemap(old, new)
    for msg in sm_msgs:
        if sm_status == "fail":
            kept.append(msg)
        elif sm_status == "warn":
            expected.append(msg)
        else:
            print("PHASE5C_SITEMAP_OK", msg)

    # 忽略 seo_diff 原始 sitemap FAIL（已由集合比對取代）
    fails_wo_sitemap = [f for f in fails if not f.startswith(SITEMAP_FAIL_PREFIX)]

    # 2) tools/index.html meta：解析實際不同的 key
    for f in fails_wo_sitemap:
        if is_tools_index_meta_line(f):
            status, reason = classify_tools_meta(f)
            if status == "warn":
                expected.append(reason + " | " + f)
            else:
                kept.append(reason + " | " + f)
        else:
            kept.append(f)

    # 3) EXPECTED_NEW_PATHS 必須參與判斷
    added = list_added_files(old, new)
    unexpected_files = sorted(p for p in added if p not in EXPECTED_NEW_PATHS)
    expected_files = sorted(p for p in added if p in EXPECTED_NEW_PATHS)
    if unexpected_files:
        kept.append("新增檔案超出 EXPECTED_NEW_PATHS：%s" % unexpected_files)
    if expected_files:
        expected.append("預期新增檔案：%s" % expected_files)
    # 新站必須具備三個新工具頁（不論是否相對舊站為「新增」）
    for tool_url in EXPECTED_NEW_TOOL_URLS:
        rel_html = urlsplit(tool_url).path.strip("/") + "/index.html"
        if not (Path(new) / rel_html).is_file():
            kept.append("新站缺少預期工具頁：%s" % rel_html)

    print("== PHASE5C_EXPECTED_WARN（新工具 SEO，非破壞）")
    if expected:
        for x in expected:
            print("  " + x)
    else:
        print("  無")
    print("== PHASE5C_REAL_FAIL")
    if kept:
        for x in kept:
            print("  " + x)
    else:
        print("  無")
    print("EXPECTED_NEW_PATHS", sorted(EXPECTED_NEW_PATHS))
    print("PHASE5C_SITEMAP_STATUS", sm_status)
    print("PHASE5C_RESULT", "FAIL" if kept else "PASS")
    return 1 if kept else 0


if __name__ == "__main__":
    sys.exit(main())
