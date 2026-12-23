#!/usr/bin/env node
/* DB-29：統一編號／載具驗證器與藍新 MPG 加解密驗簽工具的單元測試。
   執行：node qa/db29_check.js  */
"use strict";
const assert = require("assert");
const path = require("path");
const fs = require("fs");
const crypto = require("crypto");
const C = require(path.join(__dirname, "..", "static", "tool-core.js"));

let passed = 0, failed = 0;
async function t(name, fn) {
  try { await fn(); passed++; console.log("ok   " + name); }
  catch (e) { failed++; console.log("FAIL " + name + "\n     " + (e && e.stack ? e.stack.split("\n").slice(0, 3).join("\n     ") : e)); }
}
const V = (s, type) => C.twIdValidate(s, type || "auto");

/* ---------- 獨立參考實作（不共用 tool-core 程式碼） ---------- */
function refTaxId(v) {
  if (!/^[0-9]{8}$/.test(v)) return false;
  const W = [1, 2, 1, 2, 1, 2, 4, 1];
  let sum = 0;
  for (let i = 0; i < 8; i++) { const p = Number(v[i]) * W[i]; sum += Math.floor(p / 10) + (p % 10); }
  return sum % 5 === 0 || (v[6] === "7" && (sum + 1) % 5 === 0);
}

(async () => {
  // 統一編號
  const taxCases = [
    ["04595257", true], ["04595252", true], ["12345675", true], ["12345670", true],
    ["10458575", true], ["10458574", true], ["10458570", true],
    ["12345678", false], ["04595250", false], ["00000000", true],
  ];
  for (const [v, exp] of taxCases) {
    await t("taxid " + v + " => " + exp, () => {
      const r = V(v);
      assert.strictEqual(r.type, "taxid");
      assert.strictEqual(r.valid, exp);
      assert.strictEqual(r.valid, refTaxId(v));
      assert.ok(r.breakdown && r.breakdown.rows.length === 8);
    });
  }
  await t("taxid new-only flag 04595252 / 12345670", () => {
    assert.strictEqual(V("04595252").breakdown.newOnly, true);
    assert.strictEqual(V("12345670").breakdown.newOnly, true);
    assert.strictEqual(V("04595257").breakdown.newOnly, false);
  });
  await t("taxid 7th-digit exception flag", () => {
    const b = V("12345670").breakdown;
    assert.strictEqual(b.seventhIs7, true);
    assert.strictEqual(b.usedSeventhException, true);
    assert.strictEqual(b.sum, 34);
    const c = V("12345675").breakdown;
    assert.strictEqual(c.sum, 39);
    assert.strictEqual(c.rows[6].product, 28);
    assert.strictEqual(c.rows[6].contrib, 10);
  });
  await t("taxid breakdown weights and sum", () => {
    const b = V("04595257").breakdown;
    assert.deepStrictEqual(b.rows.map(r => r.weight), [1, 2, 1, 2, 1, 2, 4, 1]);
    assert.strictEqual(b.sum, 40);
  });
  await t("taxid exhaustive vs reference (all 7th-digit variants)", () => {
    let n = 0;
    for (let seventh = 0; seventh <= 9; seventh++) {
      for (let last = 0; last <= 9; last++) {
        for (const prefix of ["045952", "123456", "532125", "000000", "999999"]) {
          const v = prefix + seventh + last;
          assert.strictEqual(V(v).valid, refTaxId(v), v);
          n++;
        }
      }
    }
    assert.strictEqual(n, 500);
  });
  await t("taxid invalid length / chars / spaces", () => {
    for (const v of ["0459525", "045952577", "0459525A", " 04595257", "04595257 ", "０４５９５２５７", "0459-5257"]) {
      assert.strictEqual(V(v, "taxid").valid, false, JSON.stringify(v));
    }
    assert.match(V("0459525", "taxid").reason, /7 碼/);
    assert.match(V(" 04595257", "taxid").reason, /空白/);
  });

  // 手機條碼
  await t("mobile barcode valid", () => {
    for (const v of ["/AB12+-.", "/1234567", "/.......", "/+++++++", "/-------", "/ZZZZZZZ"]) {
      const r = V(v); assert.strictEqual(r.type, "mobile", v); assert.strictEqual(r.valid, true, v);
    }
  });
  await t("mobile barcode invalid", () => {
    for (const v of ["/ab12+-.", "AB12+-.", "/AB12+-", "/AB12+-..", "/AB12_-. ", "/AB12 -.", "/ＡＢ１２＋－．"]) {
      assert.strictEqual(V(v, "mobile").valid, false, JSON.stringify(v));
    }
    assert.match(V("/ab12+-.").reason, /小寫/);
  });

  // 自然人憑證
  await t("citizen cert", () => {
    assert.strictEqual(V("AB12345678901234").valid, true);
    assert.strictEqual(V("AB12345678901234").type, "citizen");
    for (const v of ["ab12345678901234", "AB1234567890123", "AB123456789012345", "A112345678901234", "AB1234567890123A", "AB 2345678901234"]) {
      assert.strictEqual(V(v, "citizen").valid, false, v);
    }
  });

  // 捐贈碼
  await t("donation code", () => {
    for (const v of ["168", "919", "1234567", "000"]) assert.strictEqual(V(v, "donation").valid, true, v);
    for (const v of ["12", "12345678", "16A", "1 8", ""]) assert.strictEqual(V(v, "donation").valid, false, JSON.stringify(v));
    assert.strictEqual(V("168").type, "donation");
    assert.strictEqual(V("1234567").type, "donation");
  });
  await t("explicit type overrides auto detection", () => {
    assert.strictEqual(V("12345678", "donation").valid, false);
    assert.strictEqual(V("12345678", "donation").type, "donation");
    assert.strictEqual(V("/AB12+-.", "taxid").valid, false);
  });
  await t("empty input", () => { assert.strictEqual(V("").valid, false); assert.match(V("").reason, /沒有輸入/); });

  // 批次
  await t("batch stats, blank lines ignored, line numbers kept", () => {
    const b = C.twIdBatch("04595257\r\n\r\n/AB12+-.\n   \n12345678\n168\n", "auto");
    assert.strictEqual(b.total, 4);
    assert.strictEqual(b.pass, 3);
    assert.strictEqual(b.fail, 1);
    assert.strictEqual(b.blank, 3);
    assert.deepStrictEqual(b.rows.map(r => r.line), [1, 3, 5, 6]);
  });
  await t("batch respects explicit type", () => {
    const b = C.twIdBatch("168\n04595257", "donation");
    assert.strictEqual(b.pass, 1);
    assert.strictEqual(b.rows[1].type, "donation");
  });

  // CSV
  await t("csv BOM, CRLF, escaping", () => {
    const b = C.twIdBatch('04595257\n"a,b"\n=1+1\n+cmd\n-x\n@y', "auto");
    const csv = C.twIdBatchCsv(b);
    assert.strictEqual(csv.charCodeAt(0), 0xFEFF);
    assert.ok(csv.endsWith("\r\n"));
    const lines = csv.slice(1).split("\r\n");
    assert.strictEqual(lines[0], "行號,輸入內容,判定類型,結果,說明");
    assert.ok(csv.includes('"\"a,b\""'), "comma/quote escaping");
    assert.ok(csv.includes(",'=1+1,"), "formula =");
    assert.ok(csv.includes(",'+cmd,"), "formula +");
    assert.ok(csv.includes(",'-x,"), "formula -");
    assert.ok(csv.includes(",'@y,"), "formula @");
    assert.strictEqual(C.csvCell('x"y'), '"x""y"');
    assert.strictEqual(C.csvCell("a\nb"), '"a\nb"');
  });

  // ---------- 藍新 MPG ----------
  const KEY = "Fs5cX1TGqYM2PpdbE14a9H83YQSQF5jn", IV = "C6AcmfqJILwgnhIP";
  const QUERY = "MerchantID=MS127874575&RespondType=String&TimeStamp=1695795410&Version=2.0&MerchantOrderNo=Vanespl_ec_1695795410&Amt=30&ItemDesc=test&NotifyURL=https%3A%2F%2Fwebhook.site%2Fd4db5ad1-2278-466a-9d66-78585c0dbadb";
  const TI = "f79eac33c4f3245d58f17b544c5d38b09457a6d77e77bae6f10fcc7236fe153ccef1a80001c0746afc063a7570f80ad970d8a32c72332c9ec5547410188007876bdca2bafa52d07d31b6b183f2204d6e4feee6d245e286ab198cf95422ad5843c7696fc943cbb65979ad207607d4b5d97dac4a90ccd5e7a37adb7d7062e838be09d94e8c5dfa145c048e17feabe58c2e310792f0f50f5af32961ffb07ff6649ae1021ad558242551de5f09316e3182e198775e5d1ad5b66a70be290004de750fa85d86b0c2f087b40005d89e048be2ab6fd83f1c522494c093426a10a1f73fe4";
  const SHA = "84E4D9F96537E029F8450BE1E759080F9AF6995921B7F6F9AAFDDD2C36E7B287";
  const OLD_KEY = "12345678901234567890123456789012", OLD_IV = "1234567890123456";
  const OLD_TI = "ff91c8aa01379e4de621a44e5f11f72e4d25bdb1a18242db6cef9ef07d80b0165e476fd1d9acaa53170272c82d122961e1a0700a7427cfa1cf90db7f6d6593bbc93102a4d4b9b66d9974c13c31a7ab4bba1d4e0790f0cbbbd7ad64c6d3c8012a601ceaa808bff70f94a8efa5a4f984b9d41304ffd879612177c622f75f4214fa";
  const OLD_SHA = "EA0A6CC37F40C1EA5692E7CBB8AE097653DF3E91365E6A9CD7E91312413C7BB8";
  const params = C.paramsFromForm(QUERY).params;

  await t("newebpay official manual vector encrypt + TradeSha", async () => {
    const r = await C.newebMpgEncrypt(params, KEY, IV);
    assert.strictEqual(r.ok, true, JSON.stringify(r.errors));
    assert.strictEqual(r.query, QUERY);
    assert.strictEqual(r.tradeInfo, TI);
    assert.strictEqual(r.tradeSha, SHA);
    assert.ok(/^[0-9a-f]+$/.test(r.tradeInfo));
    assert.ok(/^[0-9A-F]{64}$/.test(r.tradeSha));
  });
  await t("newebpay MPG_1.1.1 vector (existing site vector) still matches", async () => {
    const ps = [["MerchantID", "3430112"], ["RespondType", "JSON"], ["TimeStamp", "1485232229"], ["Version", "1.4"], ["MerchantOrderNo", "S_1485232229"], ["Amt", "40"], ["ItemDesc", "UnitTest"]].map(([key, value]) => ({ key, value }));
    const r = await C.newebMpgEncrypt(ps, OLD_KEY, OLD_IV);
    assert.strictEqual(r.tradeInfo, OLD_TI);
    assert.strictEqual(r.tradeSha, OLD_SHA);
  });
  await t("newebpay decrypt + verify match / mismatch / none (case-insensitive sha)", async () => {
    let d = await C.newebMpgDecryptVerify(TI, KEY, IV, SHA);
    assert.strictEqual(d.ok, true); assert.strictEqual(d.decrypt.text, QUERY);
    assert.strictEqual(d.shaStatus, "match"); assert.strictEqual(d.computedSha, SHA);
    d = await C.newebMpgDecryptVerify(TI.toUpperCase(), KEY, IV, SHA.toLowerCase());
    assert.strictEqual(d.ok, true); assert.strictEqual(d.shaStatus, "match");
    d = await C.newebMpgDecryptVerify(TI, KEY, IV, "00".repeat(32));
    assert.strictEqual(d.shaStatus, "mismatch");
    d = await C.newebMpgDecryptVerify(TI, KEY, IV, "");
    assert.strictEqual(d.ok, true); assert.strictEqual(d.shaStatus, "none");
    d = await C.newebMpgDecryptVerify("  " + TI + "\n", KEY, IV, " " + SHA + " ");
    assert.strictEqual(d.ok, true); assert.strictEqual(d.shaStatus, "match");
  });
  await t("newebpay round-trip incl. Chinese, spaces, symbols, across padding boundaries", async () => {
    for (let n = 0; n < 40; n++) {
      const ps = [{ key: "MerchantID", value: "MS1" }, { key: "ItemDesc", value: "測試 商品~!*()" + "x".repeat(n) }, { key: "Amt", value: "30" }];
      const r = await C.newebMpgEncrypt(ps, KEY, IV);
      assert.strictEqual(r.ok, true);
      const d = await C.newebMpgDecryptVerify(r.tradeInfo, KEY, IV, r.tradeSha);
      assert.strictEqual(d.ok, true, "n=" + n);
      assert.strictEqual(d.decrypt.text, r.query, "n=" + n);
      assert.strictEqual(d.shaStatus, "match");
      const back = d.decrypt.form;
      assert.strictEqual(back[1].value, ps[1].value);
    }
  });
  await t("newebpay invalid key / IV lengths", async () => {
    let r = await C.newebMpgEncrypt(params, KEY.slice(1), IV);
    assert.strictEqual(r.ok, false); assert.match(r.errors.join(" "), /HashKey/);
    r = await C.newebMpgEncrypt(params, KEY, IV + "0");
    assert.strictEqual(r.ok, false); assert.match(r.errors.join(" "), /HashIV/);
    r = await C.newebMpgEncrypt(params, "", "");
    assert.strictEqual(r.ok, false);
    const d = await C.newebMpgDecryptVerify(TI, KEY.slice(0, 31), IV, SHA);
    assert.strictEqual(d.ok, false); assert.match(d.errors.join(" "), /HashKey/);
  });
  await t("newebpay bad hex / odd length / wrong block size", async () => {
    let d = await C.newebMpgDecryptVerify("zz" + TI.slice(2), KEY, IV, "");
    assert.strictEqual(d.ok, false); assert.match(d.errors.join(" "), /十六進位以外/);
    d = await C.newebMpgDecryptVerify(TI.slice(1), KEY, IV, "");
    assert.strictEqual(d.ok, false); assert.match(d.errors.join(" "), /奇數/);
    d = await C.newebMpgDecryptVerify(TI.slice(0, 30), KEY, IV, "");
    assert.strictEqual(d.ok, false); assert.match(d.errors.join(" "), /16 的倍數/);
    d = await C.newebMpgDecryptVerify("", KEY, IV, "");
    assert.strictEqual(d.ok, false);
  });
  await t("newebpay wrong key => decrypt failure or padding failure", async () => {
    const d = await C.newebMpgDecryptVerify(TI, "Gs5cX1TGqYM2PpdbE14a9H83YQSQF5jn", IV, SHA);
    assert.strictEqual(d.ok, false);
    assert.strictEqual(d.shaStatus, "mismatch");
  });
  await t("newebpay tampered ciphertext detected by TradeSha", async () => {
    const tam = TI.slice(0, -2) + (TI.slice(-2) === "00" ? "01" : "00");
    const d = await C.newebMpgDecryptVerify(tam, KEY, IV, SHA);
    assert.strictEqual(d.shaStatus, "mismatch");
  });

  // ---------- 獨立 Python / Node crypto 交叉驗證（標準 PKCS#7 16-byte） ----------
  await t("cross-check vs Node crypto (independent) for many lengths", async () => {
    for (let n = 0; n < 48; n++) {
      const q = "MerchantID=MS127874575&ItemDesc=" + "abc" + "y".repeat(n) + "&Amt=30";
      const buf = Buffer.from(q, "utf8");
      const pad = 32 - (buf.length % 32);
      const padded = Buffer.concat([buf, Buffer.alloc(pad, pad)]);
      const c = crypto.createCipheriv("aes-256-cbc", Buffer.from(KEY), Buffer.from(IV));
      c.setAutoPadding(false); // 已手動補 32-byte 填充，避免 Node 再追加 16-byte PKCS#7
      const hex = Buffer.concat([c.update(padded), c.final()]).toString("hex");
      const ps = C.paramsFromForm(q).params;
      const r = await C.newebMpgEncrypt(ps, KEY, IV);
      assert.strictEqual(r.query, q);
      assert.strictEqual(r.tradeInfo, hex, "len " + buf.length);
      const sha = crypto.createHash("sha256").update("HashKey=" + KEY + "&" + hex + "&HashIV=" + IV).digest("hex").toUpperCase();
      assert.strictEqual(r.tradeSha, sha);
    }
  });
  const pyFile = path.join(__dirname, "db29_crosscheck.py");
  if (fs.existsSync(pyFile)) {
    await t("cross-check vs Python (qa/db29_crosscheck.py)", () => {
      const { spawnSync } = require("child_process");
      let res;
      for (const py of (process.env.PYTHON ? [process.env.PYTHON] : ["python3", "python"])) {
        res = spawnSync(py, [pyFile], { encoding: "utf8" });
        // Windows 的 python3 可能是 Microsoft Store 的替代程式（結束碼 9009），也要改試下一個
        if (!((res.error && res.error.code === "ENOENT") || res.status === 9009)) break;
      }
      process.stdout.write(res.stdout || "");
      assert.strictEqual(res.status, 0, (res.stderr || "") + (res.stdout || ""));
    });
  }

  // ---------- 靜態整合 ----------
  await t("site.json registers both tools; build wiring present", () => {
    const site = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "site.json"), "utf8"));
    const slugs = site.tools.map(x => x.slug);
    assert.ok(slugs.includes("taiwan-taxid-carrier"));
    assert.ok(slugs.includes("newebpay-mpg-crypto"));
    const build = fs.readFileSync(path.join(__dirname, "..", "build.py"), "utf8");
    assert.ok(build.includes("toolpages.taxid_widget") && build.includes("toolpages.newebmpg_widget"));
    const ui = fs.readFileSync(path.join(__dirname, "..", "static", "tool-ui.js"), "utf8");
    assert.ok(ui.includes("taxid: initTaxId") && ui.includes("newebmpg: initNewebMpg"));
  });

  console.log("\n" + passed + " passed, " + failed + " failed");
  process.exit(failed ? 1 : 0);
})();
