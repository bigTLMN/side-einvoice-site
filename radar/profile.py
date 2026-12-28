# -*- coding: utf-8 -*-
"""載入 Horizon 風格的 Processing Profile（profile.json + Markdown 提示）。"""
from __future__ import annotations

import json
import os
import re

PROFILE_ID_RE = re.compile(r"^[a-z][a-z0-9_-]*$")
REQUIRED_JSON = ("id", "name", "match", "analysis", "enrichment")


class ProfileError(ValueError):
    pass


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def load_profile(profile_dir):
    """讀取單一 profile 目錄，回傳 dict。路徑不可跳出該目錄。"""
    profile_dir = os.path.abspath(profile_dir)
    meta_path = os.path.join(profile_dir, "profile.json")
    if not os.path.isfile(meta_path):
        raise ProfileError("缺少 profile.json：" + profile_dir)
    with open(meta_path, encoding="utf-8") as f:
        meta = json.load(f)
    if not isinstance(meta, dict):
        raise ProfileError("profile.json 必須是物件")
    for key in REQUIRED_JSON:
        if key not in meta:
            raise ProfileError("profile.json 缺少 %s" % key)
    pid = meta["id"]
    if not PROFILE_ID_RE.match(pid):
        raise ProfileError("profile id 格式不正確：" + str(pid))
    enrichment = meta["enrichment"]
    if not isinstance(enrichment, dict) or "prompt" not in enrichment or "blocks" not in enrichment:
        raise ProfileError("enrichment 缺少 prompt 或 blocks")
    blocks = enrichment["blocks"]
    if not isinstance(blocks, list) or not blocks:
        raise ProfileError("enrichment.blocks 至少要有一個區塊")
    seen = set()
    primary = 0
    for block in blocks:
        bid = block.get("id")
        if not bid or not PROFILE_ID_RE.match(bid):
            raise ProfileError("block id 格式不正確")
        if bid in seen:
            raise ProfileError("block id 重複：" + bid)
        seen.add(bid)
        if block.get("type") != "section":
            raise ProfileError("目前只支援 section 區塊")
        if "tools" not in block or not isinstance(block["tools"], list):
            raise ProfileError("每個 block 都必須宣告 tools 陣列")
        for tool in block["tools"]:
            if tool not in ("history_search",):
                raise ProfileError("未知工具：" + tool)
        if block.get("primary"):
            primary += 1
    if primary > 1:
        raise ProfileError("最多只能有一個 primary 區塊")

    def resolve(rel):
        if not rel or rel.startswith("/") or ".." in rel.split("/"):
            raise ProfileError("提示路徑不可跳出 profile 目錄：" + str(rel))
        path = os.path.abspath(os.path.join(profile_dir, rel))
        if not path.startswith(profile_dir + os.sep) and path != profile_dir:
            raise ProfileError("提示路徑不可跳出 profile 目錄：" + rel)
        if not os.path.isfile(path):
            raise ProfileError("找不到提示檔：" + rel)
        return path

    match_path = resolve(meta["match"])
    analysis_path = resolve(meta["analysis"])
    enrich_path = resolve(enrichment["prompt"])
    sources_path = os.path.join(profile_dir, "sources.json")
    sources = []
    if os.path.isfile(sources_path):
        with open(sources_path, encoding="utf-8") as f:
            raw = json.load(f)
        sources = raw.get("sources") or []
    return {
        "id": pid,
        "name": meta["name"],
        "display_names": meta.get("display_names") or {},
        "dir": profile_dir,
        "match": _read(match_path),
        "analysis": _read(analysis_path),
        "enrichment": _read(enrich_path),
        "blocks": blocks,
        "content": meta.get("content") or {},
        "sources": sources,
        "raw": meta,
    }


def load_profiles(profiles_dir):
    profiles_dir = os.path.abspath(profiles_dir)
    if not os.path.isdir(profiles_dir):
        raise ProfileError("找不到 profiles 目錄：" + profiles_dir)
    out = {}
    for name in sorted(os.listdir(profiles_dir)):
        path = os.path.join(profiles_dir, name)
        if os.path.isdir(path) and os.path.isfile(os.path.join(path, "profile.json")):
            profile = load_profile(path)
            if profile["id"] in out:
                raise ProfileError("profile id 重複：" + profile["id"])
            out[profile["id"]] = profile
    if not out:
        raise ProfileError("沒有載入任何 profile")
    return out


def load_config(path):
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    if "default_profile" not in cfg:
        raise ProfileError("config.json 缺少 default_profile")
    return cfg
