#!/usr/bin/env python3
"""Isolated Phase 6 browser regression. Requires a built public/ and local Chrome.
Never deploys, merges, pushes, touches 8796, or contacts the payment provider.
"""
from argparse import ArgumentParser
from datetime import datetime
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import urlopen

from regression_result import evaluate

ROOT = Path(__file__).resolve().parents[1]
SUITES = [
    ("qa-hero", "qa", 200), ("p3qa", "p3qa", 149), ("p4qa", "p4qa", 48),
    ("p4fqa", "p4fqa", 55), ("p5aqa", "p5aqa", 60), ("p5bqa", "p5bqa", 24),
    ("p5cqa", "p5cqa", 117), ("p6qa", "p6qa", 67),
]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("--chrome", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path, help="new evidence directory outside repo")
    p.add_argument("--port", type=int, default=18820)
    p.add_argument("--node", default="node")
    a = p.parse_args()
    out = a.output.resolve()
    chrome = a.chrome.resolve()
    if ROOT == out or ROOT in out.parents or out.exists():
        p.error("output must be a new directory outside the repository")
    if a.port < 1024 or a.port > 65535 or a.port == 8796:
        p.error("use an isolated preview port, never 8796")
    if not chrome.is_file():
        p.error("Chrome executable missing")
    if not (ROOT / "public/articles/newebpay-mpg-tutorial/index.html").is_file():
        p.error("build the final checkout first")
    if git("status", "--porcelain"):
        p.error("working tree must be clean before acceptance")
    with socket.socket() as s:
        s.bind(("127.0.0.1", a.port))
    head, tree = git("rev-parse", "HEAD"), git("rev-parse", "HEAD^{tree}")
    base = f"http://127.0.0.1:{a.port}"
    out.mkdir(parents=True)
    env = dict(os.environ, BASE=base, CHROME=str(chrome), PUB=str(ROOT / "public"),
               REPO=str(ROOT), PYTHONUTF8="1")
    env.pop("FORCE_FAIL_PROBE", None)
    results = []
    with (out / "preview.log").open("wb") as server_log:
        server = subprocess.Popen([sys.executable, "serve.py", str(a.port)], cwd=ROOT,
                                  stdout=server_log, stderr=subprocess.STDOUT)
        try:
            for _ in range(50):
                if server.poll() is not None:
                    raise RuntimeError("preview startup failed")
                try:
                    with urlopen(base + "/articles/newebpay-mpg-tutorial/", timeout=1) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(.2)
            else:
                raise RuntimeError("preview failed to become ready")
            for suite, script, expected in SUITES:
                folder = out / suite
                folder.mkdir()
                result = folder / ("qa-results.json" if script == "qa" else script + ".json")
                log = folder / "run.log"
                child_env = dict(env, OUT=str(folder if script == "qa" else result),
                                 SHOTS=str(folder / "shots"), P5AQA_OUT=str(result),
                                 P5BQA_OUT=str(result), P5CQA_OUT=str(result),
                                 P6QA_OUT=str(result), P6_SHOTS=str(folder / "shots"))
                with log.open("w", encoding="utf-8") as f:
                    f.write(f"HEAD={head}\nSUITE={suite}\nBASE={base}\nSTART={now()}\n")
                    f.flush()
                    proc = subprocess.run([a.node, f"qa/{script}.js"], cwd=ROOT, env=child_env,
                                          stdout=f, stderr=subprocess.STDOUT)
                    f.write(f"\nEXIT_CODE={proc.returncode}\nEND={now()}\n")
                verdict = evaluate(suite, log, proc.returncode, head, base, result,
                                   contract="total" if suite == "p6qa" else None)
                if verdict["stats"]["total"] != expected:
                    verdict["reasons"].append(f"expected {expected} result rows")
                if suite == "p6qa" and verdict["stats"]["pass"] != expected:
                    verdict["reasons"].append("all new article checks must pass")
                if verdict["reasons"]:
                    verdict["verdict"] = "FAIL"
                results.append({"suite": suite, "exit_code": proc.returncode, **verdict})
                print(suite, verdict["verdict"], verdict["stats"], flush=True)
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
            unchanged = git("rev-parse", "HEAD") == head and git("rev-parse", "HEAD^{tree}") == tree and not git("status", "--porcelain")
            passed = len(results) == len(SUITES) and unchanged and all(r["verdict"] == "PASS" for r in results)
            (out / "summary.json").write_text(json.dumps({
                "head": head, "tree": tree, "base": base, "unchanged": unchanged,
                "results": results, "verdict": "READY FOR OWNER REVIEW" if passed else "NEEDS FIX OR RETEST"
            }, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
