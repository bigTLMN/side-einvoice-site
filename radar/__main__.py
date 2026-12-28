# -*- coding: utf-8 -*-
"""CLI：python -m radar [--dry-run] [--fixture DIR] [--write]"""
from __future__ import annotations

import argparse
import json
import os
import sys

from radar.pipeline import ROOT, run_pipeline


def main(argv=None):
    parser = argparse.ArgumentParser(description="台灣金流／電子發票 API 異動雷達管線")
    parser.add_argument("--config", default=os.path.join(ROOT, "radar", "config.json"))
    parser.add_argument("--fixture", help="fixture 目錄（需含 items.json），不連外網")
    parser.add_argument("--history-dir", action="append", default=[], help="額外歷史期別目錄，可重複")
    parser.add_argument("--date", dest="issue_date", help="期別日期 YYYY-MM-DD")
    parser.add_argument("--slug", help="期別 slug")
    parser.add_argument("--title", help="期別標題")
    parser.add_argument("--dry-run", action="store_true", help="只輸出結果，不寫檔")
    parser.add_argument("--write", action="store_true", help="寫入期別歸檔")
    parser.add_argument("--out", help="寫入目錄（預設 content/radar/issues）")
    parser.add_argument("--print-json", action="store_true", help="把期別 JSON 印到 stdout")
    args = parser.parse_args(argv)
    if args.write and args.dry_run:
        parser.error("--write 與 --dry-run 不能同時使用")
    result = run_pipeline(
        config_path=args.config,
        fixture_dir=args.fixture,
        history_dirs=args.history_dir,
        issue_date=args.issue_date,
        slug=args.slug,
        title=args.title,
        dry_run=args.dry_run or not args.write,
        write=args.write,
        out_dir=args.out,
    )
    issue = result["issue"]
    sys.stderr.write(
        "RADAR %s：抓取 %d 則，保留 %d 則，模式 %s\n"
        % (
            "DRY-RUN" if result["dry_run"] else "WRITE",
            issue["stats"]["fetched"],
            issue["stats"]["kept"],
            issue["mode"],
        )
    )
    if args.print_json or result["dry_run"] or not args.write:
        json.dump(issue, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    for path in result.get("written") or []:
        sys.stderr.write("wrote %s\n" % path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
