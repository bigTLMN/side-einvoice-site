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

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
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
    locs = "\n".join(f"  <url><loc>{HOST}{p}</loc></url>" for p in paths)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset>\n{locs}\n</urlset>\n'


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


def case(name: str, code: int, out: str, expect_zero: bool, expect_fail_substr: str | None = None, expect_warn_substr: str | None = None) -> dict:
    ok = (code == 0) if expect_zero else (code != 0)
    detail = []
    if expect_fail_substr and expect_fail_substr not in out:
        ok = False
        detail.append("missing FAIL marker: " + expect_fail_substr)
    if expect_warn_substr and expect_warn_substr not in out:
        ok = False
        detail.append("missing WARN marker: " + expect_warn_substr)
    if expect_zero and "PHASE5C_REAL_FAIL" in out:
        # REAL_FAIL 區塊應為「無」
        after = out.split("== PHASE5C_REAL_FAIL", 1)[-1]
        first = after.splitlines()[1].strip() if len(after.splitlines()) > 1 else ""
        if first != "無" and not first.startswith("=="):
            # 允許後面還有 EXPECTED_NEW_PATHS 行
            if first and first != "無":
                ok = False
                detail.append("REAL_FAIL not empty: " + first)
    status = "PASS" if ok else "FAIL"
    print(f"{status} case={name} exit={code} expect_zero={expect_zero}")
    if detail:
        for d in detail:
            print("  DETAIL", d)
    return {"name": name, "status": status, "exit": code, "detail": "; ".join(detail)}


def main() -> int:
    results = []
    with tempfile.TemporaryDirectory(prefix="seo5c-") as tmp:
        tmp_path = Path(tmp)

        # --- Case 1: description / og:description only → WARN / EXIT 0 ---
        old1, new1 = tmp_path / "c1-old", tmp_path / "c1-new"
        seed_site(old1, tools_html=page_html(description="old tools"), urls=list(BASE_URLS))
        seed_site(
            new1,
            tools_html=page_html(description="new tools with API 錯誤代碼"),
            urls=list(BASE_URLS) + [
                "/tools/api-error-codes/",
                "/tools/json-formatter/",
                "/tools/url-encode-decode/",
            ],
            extra_files={
                "tools/api-error-codes/index.html": page_html(title="API"),
                "tools/json-formatter/index.html": page_html(title="JSON"),
                "tools/url-encode-decode/index.html": page_html(title="URL"),
                "data/api-error-codes.json": "[]",
            },
        )
        code, out = run_wrapper(old1, new1)
        results.append(case(
            "1-description-og-warn",
            code, out, True,
            expect_warn_substr="description",
        ))

        # --- Case 2: title change → FAIL ---
        old2, new2 = tmp_path / "c2-old", tmp_path / "c2-new"
        seed_site(old2, tools_html=page_html(title="Tools"), urls=list(BASE_URLS))
        seed_site(new2, tools_html=page_html(title="Tools CHANGED"), urls=list(BASE_URLS))
        code, out = run_wrapper(old2, new2)
        results.append(case(
            "2-title-fail",
            code, out, False,
            expect_fail_substr="title",
        ))

        # --- Case 3: canonical change → FAIL ---
        old3, new3 = tmp_path / "c3-old", tmp_path / "c3-new"
        seed_site(old3, tools_html=page_html(canonical=f"{HOST}/tools/"), urls=list(BASE_URLS))
        seed_site(new3, tools_html=page_html(canonical=f"{HOST}/tools/wrong/"), urls=list(BASE_URLS))
        code, out = run_wrapper(old3, new3)
        results.append(case(
            "3-canonical-fail",
            code, out, False,
            expect_fail_substr="canonical",
        ))

        # --- Case 4: sitemap missing old URL → FAIL ---
        old4, new4 = tmp_path / "c4-old", tmp_path / "c4-new"
        seed_site(old4, tools_html=page_html(), urls=list(BASE_URLS))
        seed_site(new4, tools_html=page_html(), urls=["/", "/articles/", "/tools/", "/about/"])  # missing /services/
        code, out = run_wrapper(old4, new4)
        results.append(case(
            "4-sitemap-missing-old-fail",
            code, out, False,
            expect_fail_substr="缺少舊站 URL",
        ))

        # --- Case 5: sitemap unexpected extra URL → FAIL ---
        old5, new5 = tmp_path / "c5-old", tmp_path / "c5-new"
        seed_site(old5, tools_html=page_html(), urls=list(BASE_URLS))
        seed_site(new5, tools_html=page_html(), urls=list(BASE_URLS) + ["/tools/unexpected/"])
        code, out = run_wrapper(old5, new5)
        results.append(case(
            "5-sitemap-unexpected-fail",
            code, out, False,
            expect_fail_substr="非預期新增 URL",
        ))

        # --- Case 6: sitemap exactly three new tools → WARN / EXIT 0 ---
        old6, new6 = tmp_path / "c6-old", tmp_path / "c6-new"
        seed_site(old6, tools_html=page_html(), urls=list(BASE_URLS))
        seed_site(
            new6,
            tools_html=page_html(),  # same meta
            urls=list(BASE_URLS) + [
                "/tools/api-error-codes/",
                "/tools/json-formatter/",
                "/tools/url-encode-decode/",
            ],
            extra_files={
                "tools/api-error-codes/index.html": page_html(title="API"),
                "tools/json-formatter/index.html": page_html(title="JSON"),
                "tools/url-encode-decode/index.html": page_html(title="URL"),
                "data/api-error-codes.json": "[]",
            },
        )
        code, out = run_wrapper(old6, new6)
        results.append(case(
            "6-sitemap-three-tools-warn",
            code, out, True,
            expect_warn_substr="預期新增三工具",
        ))

    failed = sum(1 for r in results if r["status"] != "PASS")
    print("TOTAL", len(results), "PASS", len(results) - failed, "FAIL", failed)
    for r in results:
        print("RESULT", r["status"], r["name"], "exit=" + str(r["exit"]), r["detail"] or "")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
