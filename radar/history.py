# -*- coding: utf-8 -*-
"""history_search：在過去期別 JSON 裡用詞重疊找出前因後果。"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta

from radar.select import normalize_url


def tokenize(text):
    text = (text or "").lower()
    words = re.findall(r"[a-z0-9_.+-]{2,}", text)
    cjk = re.findall(r"[\u3400-\u9fff]+", text)
    grams = []
    for chunk in cjk:
        if len(chunk) == 1:
            grams.append(chunk)
        else:
            grams.extend(chunk[i:i + 2] for i in range(len(chunk) - 1))
            if len(chunk) >= 3:
                grams.extend(chunk[i:i + 3] for i in range(len(chunk) - 2))
    return words + grams


def _issue_date(issue, filename):
    if issue.get("date"):
        return issue["date"]
    m = re.match(r"(\d{4}-\d{2}-\d{2})", filename)
    return m.group(1) if m else ""


def load_history(issues_dir, extra_dirs=None):
    records = []
    dirs = [issues_dir] + list(extra_dirs or [])
    for folder in dirs:
        if not folder or not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            if not name.endswith(".json"):
                continue
            path = os.path.join(folder, name)
            with open(path, encoding="utf-8") as f:
                issue = json.load(f)
            issue_date = _issue_date(issue, name)
            for item in issue.get("items") or []:
                records.append({
                    "issue_slug": issue.get("slug") or name[:-5],
                    "issue_title": issue.get("title") or "",
                    "issue_date": issue_date,
                    "filename": name,
                    "title": item.get("title") or "",
                    "url": item.get("url") or "",
                    "summary": item.get("summary") or item.get("one_liner") or "",
                    "tags": item.get("tags") or [],
                    "provider": item.get("provider") or "",
                })
    return records


def history_search(query, records, current_url="", current_date="", days=90, limit=3):
    q_tokens = set(tokenize(query))
    if not q_tokens:
        return []
    current_norm = normalize_url(current_url)
    cutoff = None
    if current_date:
        try:
            cutoff = datetime.strptime(current_date[:10], "%Y-%m-%d").date()
        except ValueError:
            cutoff = None
    scored = []
    seen_urls = set()
    for rec in records:
        url_n = normalize_url(rec["url"])
        if current_norm and url_n == current_norm:
            continue
        if url_n in seen_urls:
            continue
        if cutoff and rec.get("issue_date"):
            try:
                d = datetime.strptime(rec["issue_date"][:10], "%Y-%m-%d").date()
            except ValueError:
                d = None
            if d is not None:
                if d >= cutoff:
                    continue
                if days and d < cutoff - timedelta(days=int(days)):
                    continue
        blob = " ".join([rec["title"], rec["summary"], " ".join(rec.get("tags") or []), rec.get("provider") or ""])
        tokens = tokenize(blob)
        if not tokens:
            continue
        title_tokens = set(tokenize(rec["title"]))
        overlap = q_tokens & set(tokens)
        if not overlap:
            continue
        score = len(overlap) + 1.5 * len(q_tokens & title_tokens)
        scored.append((score, rec))
        seen_urls.add(url_n)
    scored.sort(key=lambda x: (-x[0], x[1].get("issue_date") or "", x[1].get("title") or ""))
    out = []
    for score, rec in scored[:limit]:
        out.append({
            "score": round(score, 2),
            "issue_date": rec["issue_date"],
            "issue_slug": rec["issue_slug"],
            "title": rec["title"],
            "url": rec["url"],
            "summary": (rec["summary"] or "")[:500],
            "filename": rec["filename"],
        })
    return out
