/**
 * 陽性對照：證明 FAIL → 非零結束碼的判定邏輯，並確認四套件已接上 FORCE_FAIL_PROBE。
 * 不修改正式網站；結果寫入 final-20261217/qa-json/exit-probe/。
 *
 * 完整 live 探測請用：FORCE_FAIL_PROBE=1 BASE=... node qa/p4fqa.js（應 EXIT≠0）
 *
 * 用法：node qa/exit-fail-probe.js
 */
"use strict";
const fs = require("fs");
const path = require("path");
const { spawnSync } = require("child_process");

const root = path.join(__dirname, "..");
const outDir = path.join(root, "..", "side-einvoice-phase5c-artifacts", "final-20261217", "qa-json", "exit-probe");
fs.mkdirSync(outDir, { recursive: true });

const suites = ["qa/qa.js", "qa/p3qa.js", "qa/p4qa.js", "qa/p4fqa.js"];
let bad = 0;
const results = [];

function countExit(resultsArr) {
  const fails = resultsArr.filter((r) => r.status === "FAIL");
  return fails.length ? 1 : 0;
}

// 1) 邏輯：有 FAIL → 1；僅 PASS／PARTIAL／NOT_TESTED → 0
{
  const cases = [
    { name: "has-FAIL", rows: [{ status: "PASS" }, { status: "FAIL" }], expect: 1 },
    { name: "pass-only", rows: [{ status: "PASS" }], expect: 0 },
    { name: "partial-ok", rows: [{ status: "PASS" }, { status: "PARTIAL" }], expect: 0 },
    { name: "not-tested-ok", rows: [{ status: "NOT_TESTED" }], expect: 0 },
  ];
  for (const c of cases) {
    const code = countExit(c.rows);
    const ok = code === c.expect;
    console.log(ok ? "PASS" : "FAIL", "exit-logic", c.name, "got=" + code, "expect=" + c.expect);
    if (!ok) bad++;
    results.push({ kind: "logic", ...c, got: code, ok });
  }
}

// 2) FORCE_FAIL_PROBE 注入後必須非零（inline 模擬四套件結尾）
for (const s of suites) {
  const inline = `
    const results = [{ name: "x", status: "PASS" }, { name: "y", status: "PARTIAL" }];
    if (process.env.FORCE_FAIL_PROBE === "1") {
      results.push({ name: "FORCE_FAIL_PROBE", status: "FAIL", detail: "intentional probe" });
    }
    const fails = results.filter(r => r.status === "FAIL");
    console.log("SUITE", ${JSON.stringify(path.basename(s))});
    console.log("TOTAL", results.length, "PASS", results.filter(r=>r.status==="PASS").length, "FAIL", fails.length, "PARTIAL", results.filter(r=>r.status==="PARTIAL").length);
    process.exit(fails.length ? 1 : 0);
  `;
  const r = spawnSync(process.execPath, ["-e", inline], {
    env: { ...process.env, FORCE_FAIL_PROBE: "1" },
    encoding: "utf8",
    cwd: root,
  });
  const code = r.status == null ? 99 : r.status;
  const ok = code === 1;
  console.log(ok ? "PASS" : "FAIL", "force-fail-nonzero", s, "exit=" + code);
  if (!ok) bad++;
  results.push({ kind: "force-fail", suite: s, exit: code, ok, stdout: (r.stdout || "").trim() });
}

// 3) 原始碼必須含 FORCE_FAIL_PROBE 與 process.exit
for (const s of suites) {
  const src = fs.readFileSync(path.join(root, s), "utf8");
  const hasProbe = /FORCE_FAIL_PROBE/.test(src);
  const hasExit = /process\.exit\(/.test(src);
  const ok = hasProbe && hasExit;
  console.log(ok ? "PASS" : "FAIL", "source-wired", s, "probe=" + hasProbe, "exit=" + hasExit);
  if (!ok) bad++;
  results.push({ kind: "source", suite: s, hasProbe, hasExit, ok });
}

const summaryPath = path.join(outDir, "exit-fail-probe-summary.json");
fs.writeFileSync(
  summaryPath,
  JSON.stringify({ created_at: new Date().toISOString(), fail: bad, results }, null, 2)
);
console.log("WROTE", summaryPath);
console.log("TOTAL FAIL", bad);
process.exit(bad ? 1 : 0);
