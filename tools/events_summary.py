#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""彙總本機轉換事件 JSONL。

用法：
    python3 tools/events_summary.py --summary [--date YYYY-MM-DD] [--json]
預設日期為 UTC 今日。不提供 HTTP 彙總端點。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRAFFIC_KEYS = ("public", "qa", "internal", "bot")
TRAFFIC_TYPE_KEYS = frozenset(TRAFFIC_KEYS)
LEGACY_TRAFFIC_KEYS = frozenset(("public", "internal", "bot"))


def events_dir():
    override = os.environ.get("EINVOICE_EVENTS_DIR")
    if override:
        return override
    return os.path.join(ROOT, "data", "events")


def empty_bucket():
    return {"by_event": {}, "by_event_target": {}}


def resolve_bucket(row):
    """Pick public/qa/internal/bot. Old rows without traffic_type still parse."""
    traffic_type = row.get("traffic_type")
    if isinstance(traffic_type, str) and traffic_type in TRAFFIC_TYPE_KEYS:
        bucket = traffic_type
    else:
        traffic = row.get("traffic")
        if not isinstance(traffic, str) or traffic not in LEGACY_TRAFFIC_KEYS:
            return None
        bucket = traffic
    if row.get("is_internal") is True and bucket == "public":
        bucket = "internal"
    return bucket


def summarize(path):
    totals = {k: 0 for k in TRAFFIC_KEYS}
    by_traffic = {k: empty_bucket() for k in TRAFFIC_KEYS}
    event_counts = {k: defaultdict(int) for k in TRAFFIC_KEYS}
    pair_counts = {k: defaultdict(int) for k in TRAFFIC_KEYS}
    bad = 0
    count = 0
    if not os.path.isfile(path):
        return {
            "count": 0,
            "bad_lines": 0,
            "totals": totals,
            "by_traffic": by_traffic,
        }
    with open(path, encoding="utf-8") as f:
        for line in f:
            raw = line.strip()
            if not raw:
                continue
            try:
                row = json.loads(raw)
            except ValueError:
                bad += 1
                continue
            if not isinstance(row, dict):
                bad += 1
                continue
            event = row.get("event")
            traffic = resolve_bucket(row)
            if traffic not in TRAFFIC_KEYS or not isinstance(event, str) or not event:
                bad += 1
                continue
            target = row.get("target") or ""
            if not isinstance(target, str):
                bad += 1
                continue
            totals[traffic] += 1
            event_counts[traffic][event] += 1
            pair_counts[traffic][event + "\t" + target] += 1
            count += 1
    for traffic in TRAFFIC_KEYS:
        by_traffic[traffic]["by_event"] = dict(sorted(event_counts[traffic].items()))
        by_traffic[traffic]["by_event_target"] = dict(sorted(pair_counts[traffic].items()))
    return {
        "count": count,
        "bad_lines": bad,
        "totals": totals,
        "by_traffic": by_traffic,
    }


def render_text(day, data):
    lines = [
        "date %s UTC" % day,
        "count %d" % data["count"],
        "bad_lines %d" % data["bad_lines"],
        "public %d" % data["totals"]["public"],
        "qa %d" % data["totals"]["qa"],
        "internal %d" % data["totals"]["internal"],
        "bot %d" % data["totals"]["bot"],
        "excluded %d (qa/internal/bot)"
        % (
            data["totals"]["qa"]
            + data["totals"]["internal"]
            + data["totals"]["bot"]
        ),
    ]
    for traffic in TRAFFIC_KEYS:
        bucket = data["by_traffic"][traffic]
        lines.append("[%s] by event" % traffic)
        if bucket["by_event"]:
            for event, n in bucket["by_event"].items():
                lines.append("  %s %d" % (event, n))
        else:
            lines.append("  (none)")
        lines.append("[%s] by event+target" % traffic)
        if bucket["by_event_target"]:
            for key, n in bucket["by_event_target"].items():
                event, _, target = key.partition("\t")
                lines.append("  %s %s %d" % (event, target or "-", n))
        else:
            lines.append("  (none)")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Summarize local conversion events")
    parser.add_argument("--summary", action="store_true", help="print summary")
    parser.add_argument("--date", default="", help="UTC date YYYY-MM-DD")
    parser.add_argument("--json", action="store_true", help="JSON output")
    args = parser.parse_args(argv)
    if not args.summary:
        parser.error("use --summary")
    day = args.date.strip() if args.date else datetime.now(timezone.utc).strftime("%Y-%m-%d")
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        print("invalid --date", file=sys.stderr)
        return 2
    path = os.path.join(events_dir(), day + ".jsonl")
    data = summarize(path)
    data["date"] = day
    if args.json:
        sys.stdout.write(json.dumps(data, ensure_ascii=True, indent=2) + "\n")
    else:
        sys.stdout.write(render_text(day, data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
