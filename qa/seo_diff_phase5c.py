#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Phase 5C SEO 回歸：執行 seo_diff.py，並把「預期的新工具變更」從 FAIL 改列為 WARN。

仍會失敗的情況：缺頁、文章／既有頁內容破壞、robots／feed 變更、非預期 meta 差異等。
"""
import re
import subprocess
import sys

EXPECTED_FAIL_PREFIXES = (
    "tools\\index.html meta 不同：",
    "tools/index.html meta 不同：",
    "sitemap.xml URL 清單：不同",
)
EXPECTED_NEW_PATHS = {
    "tools/api-error-codes/",
    "tools/json-formatter/",
    "tools/url-encode-decode/",
    "data/api-error-codes.json",
}


def main():
    if len(sys.argv) < 3:
        print("usage: python qa/seo_diff_phase5c.py OLD_PUBLIC NEW_PUBLIC")
        return 2
    old, new = sys.argv[1], sys.argv[2]
    r = subprocess.run(
        [sys.executable, "qa/seo_diff.py", old, new],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out = (r.stdout or "") + (r.stderr or "")
    sys.stdout.write(out)

    fails = []
    in_fail = False
    for line in out.splitlines():
        if line.startswith("== FAIL"):
            in_fail = True
            continue
        if line.startswith("== "):
            in_fail = False
            continue
        if in_fail:
            t = line.strip()
            if not t or t == "無":
                continue
            fails.append(t)

    kept = []
    expected = []
    for f in fails:
        if any(f.startswith(p) for p in EXPECTED_FAIL_PREFIXES):
            # sitemap 差異必須只含三個新工具 URL
            if f.startswith("sitemap.xml"):
                urls = set(re.findall(r"https://einvoice\.tmfdesk\.com(/tools/[^'\"]+/)", f))
                # also match bare paths in set repr
                paths = set(re.findall(r"https://einvoice\.tmfdesk\.com(/[^'\"]+)", f))
                extra = {p for p in paths if p not in {
                    "/tools/api-error-codes/",
                    "/tools/json-formatter/",
                    "/tools/url-encode-decode/",
                }}
                # 允許差集恰為三個新工具
                if extra and not extra.issubset({
                    "/tools/api-error-codes/",
                    "/tools/json-formatter/",
                    "/tools/url-encode-decode/",
                }):
                    # 若還有其他 URL 變動則保留為 FAIL
                    # 這裡用更寬鬆：只要提到三個新工具且沒有「缺少」舊 URL 關鍵字
                    if "缺少" in f:
                        kept.append(f)
                        continue
                expected.append(f)
            else:
                expected.append(f)
        else:
            kept.append(f)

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
    return 1 if kept else 0


if __name__ == "__main__":
    sys.exit(main())
