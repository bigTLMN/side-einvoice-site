# -*- coding: utf-8 -*-
"""抓取 → 評分 → 過濾 → 去重 → 配額 → 歷史脈絡 → 產出期別檔。"""
from __future__ import annotations

import json
import os
from datetime import date

from radar.enrich import enrich_item, llm_configured
from radar.fetch import collect
from radar.history import load_history
from radar.profile import load_config, load_profiles
from radar.score import score_items
from radar.select import apply_quotas, dedup_topics, dedup_urls, filter_threshold

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _today():
    return date.today().isoformat()


def run_pipeline(
    config_path=None,
    fixture_dir=None,
    history_dirs=None,
    issue_date=None,
    slug=None,
    title=None,
    dry_run=False,
    write=False,
    out_dir=None,
):
    config_path = config_path or os.path.join(ROOT, "radar", "config.json")
    cfg = load_config(config_path)
    profiles = load_profiles(os.path.join(ROOT, cfg.get("profiles_dir") or "profiles"))
    default_id = cfg["default_profile"]
    if default_id not in profiles:
        raise SystemExit("default_profile 不存在：" + default_id)
    profile = profiles[default_id]
    sources = profile.get("sources") or []
    items, errors = collect(sources, cfg, fixture_dir=fixture_dir)
    scored = score_items(items, today=None)
    settings = ((cfg.get("processing") or {}).get("profile_settings") or {}).get(default_id) or {}
    threshold = settings.get("threshold", 6.0)
    filtered = filter_threshold(scored, threshold)
    filtered = dedup_urls(filtered)
    dropped_topics = []
    if settings.get("topic_dedup", True):
        filtered, dropped_topics = dedup_topics(filtered)
    selected, overflow = apply_quotas(filtered, cfg.get("digest") or {})
    issue_date = issue_date or _today()
    slug = slug or ("%s-radar" % issue_date)
    title = title or ("%s 台灣金流與電子發票 API 異動雷達" % issue_date)
    issues_dir = os.path.join(ROOT, cfg.get("issues_dir") or "content/radar/issues")
    records = load_history(issues_dir, extra_dirs=history_dirs)
    enriched = [enrich_item(item, profile, records, cfg, issue_date) for item in selected]
    mode = "llm" if llm_configured(cfg) and any(x.get("enrichment_mode") == "llm" for x in enriched) else "deterministic"
    issue = {
        "slug": slug,
        "title": title,
        "date": issue_date,
        "updated": issue_date,
        "description": "整理本期通過評分門檻的台灣金流、電子發票公開來源，並附官方連結與歷史對照。",
        "profile": default_id,
        "mode": mode,
        "threshold": threshold,
        "stats": {
            "fetched": len(items),
            "kept": len(enriched),
            "dropped_below_threshold": len(scored) - len(filter_threshold(scored, threshold)),
            "dropped_topic_dedup": len(dropped_topics),
            "overflow_quota": len(overflow),
            "source_errors": errors,
        },
        "items": enriched,
    }
    result = {
        "issue": issue,
        "dry_run": bool(dry_run),
        "written": [],
    }
    if dry_run or not write:
        return result
    target_dir = out_dir or issues_dir
    os.makedirs(target_dir, exist_ok=True)
    json_path = os.path.join(target_dir, slug + ".json")
    md_path = os.path.join(target_dir, slug + ".md")
    with open(json_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(issue, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(md_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(issue_to_markdown(issue))
    result["written"] = [json_path, md_path]
    return result


def issue_to_markdown(issue):
    lines = [
        "---",
        "title: %s" % issue["title"],
        "slug: %s" % issue["slug"],
        "date: %s" % issue["date"],
        "description: %s" % issue["description"],
        "---",
        "",
        "# %s" % issue["title"],
        "",
        issue["description"],
        "",
    ]
    for item in issue.get("items") or []:
        lines.append("## %s" % item["title"])
        lines.append("")
        lines.append("- 評分：%s" % item.get("score"))
        lines.append("- 來源：[%s](%s)" % (item.get("source_name") or "來源", item.get("url")))
        if item.get("published"):
            lines.append("- 公開日期：%s" % item["published"])
        lines.append("")
        lines.append(item.get("summary") or "")
        lines.append("")
        if item.get("background"):
            lines.append("**背景：** %s" % item["background"])
            lines.append("")
        if item.get("impact"):
            lines.append("**影響：** %s" % item["impact"])
            lines.append("")
        if item.get("pitfall"):
            lines.append("**踩坑：** %s" % item["pitfall"])
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"
