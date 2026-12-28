# -*- coding: utf-8 -*-
"""門檻過濾、主題去重與分類配額。"""
from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "fbclid", "gclid"}


def normalize_url(url):
    parts = urlsplit((url or "").strip())
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k.lower() not in TRACKING]
    path = parts.path.rstrip("/") or "/"
    host = (parts.netloc or "").lower()
    return urlunsplit((parts.scheme.lower(), host, path, urlencode(query), ""))


def topic_key(item):
    title = (item.get("title") or "").lower()
    title = re.sub(r"https?://\S+", " ", title)
    tokens = re.findall(r"[a-z0-9_.+-]{2,}|[\u3400-\u9fff]{2,}", title)
    stop = {"the", "and", "for", "with", "from", "release", "notes", "github"}
    keep = [t for t in tokens if t not in stop]
    if not keep:
        keep = tokens
    return " ".join(keep[:8]) or normalize_url(item.get("url") or "")


def filter_threshold(items, threshold):
    if threshold is None:
        return list(items)
    kept = []
    for item in items:
        score = (item.get("analysis") or {}).get("score")
        if score is None:
            continue
        if float(score) >= float(threshold):
            kept.append(item)
    return kept


def dedup_urls(items):
    seen = {}
    for item in items:
        key = normalize_url(item.get("url") or "")
        prev = seen.get(key)
        if prev is None or float(item["analysis"]["score"]) > float(prev["analysis"]["score"]):
            seen[key] = item
    return list(seen.values())


def dedup_topics(items):
    best = {}
    dropped = []
    ranked = sorted(items, key=lambda x: (-float(x["analysis"]["score"]), x.get("published") or "", x.get("title") or ""))
    for item in ranked:
        key = topic_key(item)
        if key in best:
            dropped.append(item)
            continue
        best[key] = item
    return list(best.values()), dropped


def apply_quotas(items, digest_cfg):
    digest_cfg = digest_cfg or {}
    max_items = int(digest_cfg.get("max_items") or 12)
    groups = digest_cfg.get("category_groups") or {}
    default_group = digest_cfg.get("default_group") or "other"
    default_limit = int(digest_cfg.get("default_group_limit") or 2)
    cat_to_group = {}
    limits = {default_group: default_limit}
    for gid, spec in groups.items():
        limits[gid] = int(spec.get("limit") or default_limit)
        for cat in spec.get("categories") or []:
            cat_to_group[cat] = gid
    ranked = sorted(items, key=lambda x: (-float(x["analysis"]["score"]), x.get("published") or "", x.get("title") or ""))
    used = {gid: 0 for gid in limits}
    selected = []
    overflow = []
    for item in ranked:
        gid = cat_to_group.get(item.get("category") or "", default_group)
        if used.get(gid, 0) >= limits.get(gid, default_limit):
            overflow.append(item)
            continue
        selected.append(item)
        used[gid] = used.get(gid, 0) + 1
        if len(selected) >= max_items:
            break
    return selected, overflow
