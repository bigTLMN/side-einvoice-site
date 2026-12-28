# -*- coding: utf-8 -*-
"""確定性 0–10 分評分：依 Profile 規則與公開來源訊號，不呼叫外部模型。"""
from __future__ import annotations

import re
from datetime import date, datetime

OFFICIAL_HOSTS = (
    "ecpay.com.tw",
    "newebpay.com",
    "ezpay.com.tw",
    "einvoice.nat.gov.tw",
    "github.com/ecpay",
    "amego.tw",
)

HIGH_KEYWORDS = (
    "api", "sdk", "checkmacvalue", "tradesha", "tradeinfo", "aes", "notifyurl",
    "returnurl", "postdata_", "流量管制", "字軌", "配號", "錯誤代碼", "手冊",
    "releases", "ndnf-", "ezp_invi", "sha256", "sha-256",
)

NOISE_KEYWORDS = (
    "抽獎", "徵才", "得獎", "優惠券", "形象廣告", "尾牙",
)

OFFTOPIC_KEYWORDS = (
    "nba", "movie", "recipe", "旅遊補助",
)


def _corpus(item):
    return " ".join([
        item.get("title") or "",
        item.get("summary") or "",
        item.get("url") or "",
        item.get("source_name") or "",
    ]).lower()


def _official(url):
    u = (url or "").lower()
    return any(host in u for host in OFFICIAL_HOSTS)


def _age_days(published, today=None):
    if not published:
        return None
    today = today or date.today()
    try:
        d = datetime.strptime(published[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
    return (today - d).days


def score_item(item, today=None):
    text = _corpus(item)
    reasons = []
    score = 3.0

    if _official(item.get("url") or ""):
        score += 2.0
        reasons.append("公開官方來源")
    else:
        score -= 1.5
        reasons.append("來源非已知官方網域")

    hits = [k for k in HIGH_KEYWORDS if k in text]
    if hits:
        add = min(3.0, 0.6 * len(hits))
        score += add
        reasons.append("命中串接關鍵字：" + "、".join(hits[:5]))

    if item.get("category") == "sdk" and ("release" in text or re.search(r"\d+\.\d+", item.get("title") or "")):
        score += 1.2
        reasons.append("官方 SDK 發行紀錄")

    if item.get("category") == "regulation":
        score += 1.0
        reasons.append("主管機關作業或規範公告")

    if item.get("category") == "docs":
        score += 0.8
        reasons.append("官方技術文件入口")

    age = _age_days(item.get("published") or "", today=today)
    if age is not None:
        if age <= 90:
            score += 1.2
            reasons.append("近 90 日內公開")
        elif age <= 400:
            score += 0.5
            reasons.append("近一年內公開")
        elif age > 1200:
            score -= 0.8
            reasons.append("公開時間較久，僅作對照")

    if any(k in text for k in NOISE_KEYWORDS):
        score -= 3.0
        reasons.append("偏行銷或非技術公告")

    if any(k in text for k in OFFTOPIC_KEYWORDS):
        score -= 5.0
        reasons.append("與台灣金流／電子發票無關")

    if not (item.get("url") or "").startswith("http"):
        score = 0.0
        reasons.append("缺少可查證網址")

    score = max(0.0, min(10.0, round(score, 1)))
    tags = []
    for label, keys in (
        ("金流", ("金流", "mpg", "checkmacvalue", "tradesha", "付款")),
        ("電子發票", ("發票", "invoice", "字軌", "載具")),
        ("SDK", ("sdk", "github.com")),
        ("規範", ("財政部", "流量管制", "配號", "einvoice.nat.gov.tw")),
        ("加密", ("aes", "sha256", "檢查碼")),
    ):
        if any(k in text for k in keys):
            tags.append(label)
    return {
        "score": score,
        "reason": "；".join(reasons) if reasons else "未命中加分條件",
        "tags": tags[:5],
        "one_liner": (item.get("summary") or item.get("title") or "")[:120],
    }


def score_items(items, today=None):
    out = []
    for item in items:
        analyzed = dict(item)
        analyzed["analysis"] = score_item(item, today=today)
        out.append(analyzed)
    return out
