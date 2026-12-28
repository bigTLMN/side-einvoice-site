# -*- coding: utf-8 -*-
"""依 Profile 區塊產出摘要；可選擇用環境變數啟用 LLM，失敗則退回確定性寫法。"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from radar.history import history_search


def _clip(text, n):
    text = (text or "").strip()
    return text if len(text) <= n else text[: n - 1] + "…"


def deterministic_blocks(item, history_hits):
    title = item.get("title") or ""
    source = item.get("source_name") or "公開來源"
    summary_src = item.get("summary") or title
    published = item.get("published") or "來源未標日期"
    summary = (
        "「%s」出自%s。公開日期：%s。%s"
        % (title, source, published, _clip(summary_src, 220))
    )
    if history_hits:
        bits = []
        for hit in history_hits[:2]:
            bits.append("%s 期〈%s〉" % (hit.get("issue_date") or "過去", hit.get("title") or ""))
        background = "過去期別可對照：%s。請以本次官方來源原文為準，歷史摘要只用來補前因。" % "；".join(bits)
    else:
        background = "目前期別庫沒有找到直接相關的舊紀錄。背景請直接核對來源頁：%s" % (item.get("url") or "")
    impact = ""
    text = ((item.get("title") or "") + " " + (item.get("summary") or "")).lower()
    if any(k in text for k in ("api", "sdk", "checkmacvalue", "aes", "notifyurl", "流量管制", "字軌", "配號", "手冊")):
        impact = "若你的系統有串接相關 API，請在測試環境重跑檢查碼、加解密或通知驗證，再對照正式環境文件版本。"
    pitfall = ""
    if "checkmacvalue" in text or "檢查碼" in text:
        pitfall = "綠界官方檢查碼說明要求納入除 CheckMacValue 以外的傳遞參數，並使用 SHA256；URL encode 結果需符合官方 .NET 規則。"
    elif "notifyurl" in text or "returnurl" in text:
        pitfall = "付款結果判定應依官方手冊對 NotifyURL／ReturnURL 的說明，不要只看前端導回頁。"
    elif "postdata_" in text or "merchantid_" in text:
        pitfall = "ezPay 電子發票外層欄位名稱含底線，業務參數放在加密後的 PostData_。"
    elif "流量管制" in text or "429" in text:
        pitfall = "財政部電子發票 API 流量管制逾限時會回應 429，查詢類 API 對相同參數另有頻率上限。"
    blocks = {"summary": summary, "background": background}
    if impact:
        blocks["impact"] = impact
    if pitfall:
        blocks["pitfall"] = pitfall
    return blocks


def llm_configured(cfg):
    llm = cfg.get("llm") or {}
    flag = os.environ.get(llm.get("enabled_env") or "RADAR_LLM", "").strip().lower()
    key = os.environ.get(llm.get("api_key_env") or "RADAR_LLM_API_KEY", "").strip()
    return flag in ("1", "true", "yes", "on") and bool(key)


def _llm_complete(cfg, system, user):
    llm = cfg.get("llm") or {}
    key = os.environ.get(llm.get("api_key_env") or "RADAR_LLM_API_KEY", "").strip()
    base = os.environ.get(llm.get("base_url_env") or "RADAR_LLM_BASE_URL", "").strip() or llm.get("default_base_url")
    model = os.environ.get(llm.get("model_env") or "RADAR_LLM_MODEL", "").strip() or llm.get("default_model")
    payload = json.dumps({
        "model": model,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }).encode("utf-8")
    req = urllib.request.Request(
        base.rstrip("/") + "/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + key,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=40) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]


def maybe_llm_blocks(cfg, profile, item, history_hits, fallback):
    if not llm_configured(cfg):
        return fallback, "deterministic"
    system = (
        "你是台灣金流與電子發票技術編輯。只使用使用者提供的來源與歷史檢索結果，"
        "輸出 JSON 物件，鍵為 summary、background、impact、pitfall。"
        "使用繁體中文（台灣用語）。不可發明日期、版本或錯誤代碼。\n\n"
        + (profile.get("enrichment") or "")
    )
    user = json.dumps({
        "item": {
            "title": item.get("title"),
            "url": item.get("url"),
            "summary": item.get("summary"),
            "published": item.get("published"),
            "source_name": item.get("source_name"),
        },
        "history_search": history_hits,
        "required_blocks": [b["id"] for b in profile.get("blocks") or []],
    }, ensure_ascii=False)
    try:
        raw = _llm_complete(cfg, system, user)
        raw = raw.strip()
        if raw.startswith("```"):
            raw = raw.strip("`")
            raw = raw.split("\n", 1)[-1]
        parsed = json.loads(raw)
        blocks = dict(fallback)
        for key in ("summary", "background", "impact", "pitfall"):
            val = parsed.get(key)
            if isinstance(val, str) and val.strip():
                blocks[key] = val.strip()
        return blocks, "llm"
    except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError, OSError, json.JSONDecodeError):
        return fallback, "deterministic"


def enrich_item(item, profile, records, cfg, issue_date):
    query = " ".join([item.get("title") or "", item.get("provider") or "", " ".join((item.get("analysis") or {}).get("tags") or [])])
    hits = history_search(
        query,
        records,
        current_url=item.get("url") or "",
        current_date=issue_date,
        days=400,
        limit=3,
    )
    fallback = deterministic_blocks(item, hits)
    blocks, mode = maybe_llm_blocks(cfg, profile, item, hits, fallback)
    analysis = item.get("analysis") or {}
    return {
        "id": item.get("id"),
        "title": item.get("title"),
        "url": item.get("url"),
        "published": item.get("published") or "",
        "source_id": item.get("source_id"),
        "source_name": item.get("source_name"),
        "category": item.get("category"),
        "provider": item.get("provider"),
        "score": analysis.get("score"),
        "score_reason": analysis.get("reason"),
        "tags": analysis.get("tags") or [],
        "summary": blocks.get("summary") or analysis.get("one_liner") or "",
        "background": blocks.get("background") or "",
        "impact": blocks.get("impact") or "",
        "pitfall": blocks.get("pitfall") or "",
        "history": hits,
        "enrichment_mode": mode,
        "sources": [{"title": item.get("source_name") or item.get("title"), "url": item.get("url")}],
    }
