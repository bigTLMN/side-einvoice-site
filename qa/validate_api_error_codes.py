#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""驗證 data/api-error-codes.json：唯一鍵、必要欄位、型別、站內連結。"""
from __future__ import annotations

import json
import os
import re
import sys
from urllib.parse import urlsplit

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

# source_url 只能指向該服務商自家官方網域（不得是 appspot／firebasestorage／luck.tw 等第三方副本）
ECPAY_SUFFIX = "ecpay.com.tw"  # 含 developers.／support.／www. 等子網域
NEWEBPAY_HOSTS = {"newebpay.com", "www.newebpay.com"}  # 藍新僅接受這兩個主機名

API_SCOPES = {
    "http_status", "transport", "transaction_status", "logistics_status",
    "success", "business_error", "tax_id_verification",
}
# 成功回應碼不得被歸為 business_error（同一數字在不同 API 語意不同，以 api_scope 區分）
SUCCESS_NOT_ERROR = {
    ("ecpay", "b2c_invoice", "1"), ("ecpay", "b2c_invoice", "4000003"), ("ecpay", "b2c_invoice", "4000004"),
}
SUGGEST = "（建議）"
OFFICIAL_PREFIX = "（官方）"
# 固定格式的官方出處註記：必須是句尾完整括號標籤，例如（官方訊息）（官方備註）
OFFICIAL_TAG_RE = re.compile(r"（官方[^）]*）\s*$")


def host_allowed(provider, url):
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
    except ValueError:
        return False, "無法解析"
    if parts.scheme != "https":
        return False, "必須使用 https：" + host
    if parts.username or parts.password:
        return False, "不可含帳密：" + host
    if provider == "newebpay":
        return host in NEWEBPAY_HOSTS, host
    if provider == "ecpay":
        return (host == ECPAY_SUFFIX or host.endswith("." + ECPAY_SUFFIX)), host
    return False, "未知服務商 %s" % provider


def step_is_marked(step):
    """排查步驟必須以「（建議）」開頭，或以固定格式註明官方出處。

    官方出處只接受：
    - 句首「（官方）」
    - 句尾「（官方…）」標籤（例如「（官方訊息）」「（官方備註）」）

    僅因句中含有「官方」兩字不得放行（例如「依官方規則調整…」）。
    """
    t = step.strip()
    if not t:
        return False
    if t.startswith(SUGGEST):
        return True
    if t.startswith(OFFICIAL_PREFIX):
        return True
    if OFFICIAL_TAG_RE.search(t):
        return True
    return False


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
        if isinstance(url, str) and url:
            ok, why = host_allowed(e.get("provider"), url)
            if not ok:
                errors.append("%s.source_url: 必須是 %s 官方網域的 https URL（目前：%s）" % (loc, e.get("provider"), why))

        scope = e.get("api_scope")
        if isinstance(scope, str) and scope not in API_SCOPES:
            errors.append("%s.api_scope: 未知值 %s（允許：%s）" % (loc, scope, ", ".join(sorted(API_SCOPES))))
        if scope == "business_error" and (e.get("provider"), e.get("product"), e.get("code")) in SUCCESS_NOT_ERROR:
            errors.append("%s: 成功碼 %s 不可歸為 business_error（請用 success 或對應 API 的 scope）" % (loc, e.get("code")))

        for j, step in enumerate(e.get("troubleshooting_steps") or []):
            if isinstance(step, str) and step.strip():
                if not step_is_marked(step):
                    errors.append(
                        "%s.troubleshooting_steps[%d]: 必須以「（建議）」開頭，或以固定格式註明官方出處"
                        "（句首「（官方）」或句尾「（官方…）」）；僅含「官方」兩字不算：%s"
                        % (loc, j, step.strip()[:40])
                    )
                if SUGGEST in step and not step.strip().startswith(SUGGEST):
                    errors.append("%s.troubleshooting_steps[%d]: 「（建議）」標記必須放在句首" % (loc, j))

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
