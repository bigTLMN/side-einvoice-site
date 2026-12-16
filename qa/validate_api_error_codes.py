#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""驗證 data/api-error-codes.json：唯一鍵、必要欄位、型別、站內連結。"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "api-error-codes.json")
SITE = os.path.join(ROOT, "site.json")

REQUIRED = [
    "provider", "product", "api_scope", "code", "official_message",
    "explanation_zh_tw", "possible_causes", "troubleshooting_steps",
    "source_url", "source_document", "verified_at",
    "related_tools", "related_articles",
]
STR_FIELDS = [
    "provider", "product", "api_scope", "code", "official_message",
    "explanation_zh_tw", "source_url", "source_document", "verified_at",
]
LIST_STR = ["possible_causes", "troubleshooting_steps", "related_tools", "related_articles"]
OPTIONAL_STR = ["source_version"]


def main() -> int:
    errors = []
    with open(DATA, encoding="utf-8") as f:
        data = json.load(f)
    with open(SITE, encoding="utf-8") as f:
        site = json.load(f)

    live_tools = {t["slug"] for t in site.get("tools", []) if t.get("status") == "live"}
    # 文章 slug 來自 content 檔名較完整；此處以 learn 鍵與 articles 路徑以外的 site 參考為輔
    article_slugs = set(site.get("learn", {}).keys())
    for art_dir in (os.path.join(ROOT, "content", "articles"),):
        if os.path.isdir(art_dir):
            for fn in os.listdir(art_dir):
                if fn.endswith(".md"):
                    # 2026-12-16-slug.md → slug
                    base = fn[:-3]
                    parts = base.split("-", 3)
                    if len(parts) >= 4:
                        article_slugs.add(parts[3])

    if "entries" not in data or not isinstance(data["entries"], list):
        print("FAIL: 缺少 entries 陣列")
        return 1

    entries = data["entries"]
    seen = {}
    for i, e in enumerate(entries):
        loc = "entries[%d]" % i
        if not isinstance(e, dict):
            errors.append("%s: 必須是物件" % loc)
            continue
        for k in REQUIRED:
            if k not in e:
                errors.append("%s: 缺少欄位 %s" % (loc, k))
        for k in STR_FIELDS:
            if k in e and not isinstance(e[k], str):
                errors.append("%s.%s: 必須是字串" % (loc, k))
            if k in e and isinstance(e[k], str) and not e[k].strip():
                errors.append("%s.%s: 不可空白" % (loc, k))
        for k in OPTIONAL_STR:
            if k in e and e[k] is not None and not isinstance(e[k], str):
                errors.append("%s.%s: 必須是字串" % (loc, k))
        for k in LIST_STR:
            if k not in e:
                continue
            if not isinstance(e[k], list):
                errors.append("%s.%s: 必須是陣列" % (loc, k))
                continue
            for j, item in enumerate(e[k]):
                if not isinstance(item, str) or not item.strip():
                    errors.append("%s.%s[%d]: 必須是非空白字串" % (loc, k, j))
        code = e.get("code")
        if isinstance(code, str) and code != code.strip():
            errors.append("%s.code: 前後不可有空白（避免遺失前導零語意）" % loc)
        if isinstance(code, (int, float)):
            errors.append("%s.code: 不可為數字型別（會遺失前導零）" % loc)

        key = (
            e.get("provider"), e.get("product"), e.get("api_scope"), e.get("code")
        )
        if key in seen:
            errors.append("%s: 重複識別鍵 %s（先前於 %s）" % (loc, key, seen[key]))
        else:
            seen[key] = loc

        url = e.get("source_url")
        if isinstance(url, str) and url and not (url.startswith("https://") or url.startswith("http://")):
            errors.append("%s.source_url: 必須是 http(s) URL" % loc)

        for slug in e.get("related_tools") or []:
            if slug not in live_tools:
                errors.append("%s.related_tools: 未知或未上線工具 %s" % (loc, slug))
        for slug in e.get("related_articles") or []:
            if slug not in article_slugs:
                errors.append("%s.related_articles: 未知文章 slug %s" % (loc, slug))

    if errors:
        print("FAIL: %d 個問題" % len(errors))
        for msg in errors[:80]:
            print(" -", msg)
        if len(errors) > 80:
            print(" - …尚有 %d 則" % (len(errors) - 80))
        return 1

    by_prov = {}
    for e in entries:
        by_prov.setdefault(e["provider"], 0)
        by_prov[e["provider"]] += 1
    print("OK: %d 筆；唯一鍵 %d；服務商 %s" % (
        len(entries), len(seen),
        ", ".join("%s=%d" % (k, v) for k, v in sorted(by_prov.items()))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
