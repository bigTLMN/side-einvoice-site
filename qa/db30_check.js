#!/usr/bin/env node
/* DB-30：綠界電子發票 Data 加解密除錯器與台灣 5% 營業稅試算器的單元測試。
   執行：node qa/db30_check.js */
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

const KEY = "ejCk326UnaZWKisg", IV = "q9jcZX8Ib9LM8wYk";

/* ---------- 獨立參考實作（Node crypto，不共用 tool-core 程式碼） ---------- */
function refUrlEncode(s, upper) {
  let o = "";
  for (const b of Buffer.from(s, "utf8")) {
    if ((b >= 48 && b <= 57) || (b >= 65 && b <= 90) || (b >= 97 && b <= 122) || b === 45 || b === 95 || b === 46) o += String.fromCharCode(b);
    else if (b === 32) o += "+";
    else { const h = b.toString(16).padStart(2, "0"); o += "%" + (upper ? h.toUpperCase() : h); }
  }
  return o;
}
function refEncrypt(plain, key, iv, upper) {
  const c = crypto.createCipheriv("aes-128-cbc", Buffer.from(key), Buffer.from(iv));
  return Buffer.concat([c.update(Buffer.from(refUrlEncode(plain, upper), "utf8")), c.final()]).toString("base64");
}
function refDecrypt(data, key, iv) {
  const d = crypto.createDecipheriv("aes-128-cbc", Buffer.from(key), Buffer.from(iv));
  const p = Buffer.concat([d.update(Buffer.from(data, "base64")), d.final()]).toString("utf8");
  return decodeURIComponent(p.replace(/\+/g, " ").replace(/%(?![0-9A-Fa-f]{2})/g, "%25"));
}

(async () => {
  // ---------- 綠界電子發票 Data ----------
  await t("official vector upper %7B", async () => {
    const r = await C.ecInvEncrypt('{"Name":"Test","ID":"A123456789"}', KEY, IV, true);
    assert.strictEqual(r.data, "uvI4yrErM37XNQkXGAgRgJAgHn2t72jahaMZzYhWL1HmvH4WV18VJDP2i9pTbC+tby5nxVExLLFyAkbjbS2Dvg==");
  });
  await t("official vector lower %7b", async () => {
    const r = await C.ecInvEncrypt('{"Name":"Test","ID":"A123456789"}', KEY, IV, false);
    assert.strictEqual(r.data, "ZD/z07UvdmL3aYz0tsVo+bFXF5VldNcns6ezyfea777KOmLiizrUNDYe+v1bh2QTT4AySf1NICgXxWXB6f7c6A==");
  });
  await t("step 1 URL encode uses PHP urlencode rules (!*'()~ encoded, space -> +)", async () => {
    const r = await C.ecInvEncrypt('{"a":"!()*\'-_.~+%&/ x"}', KEY, IV, true);
    assert.ok(r.ok);
    assert.strictEqual(r.encoded, refUrlEncode('{"a":"!()*\'-_.~+%&/ x"}', true));
    assert.ok(r.encoded.includes("%21%28%29%2A") && r.encoded.includes("%27") && r.encoded.includes("%7E") && r.encoded.includes("+x"));
    assert.ok(r.encoded.includes("-_."));
  });
  const vectors = [
    '{"ItemName":"台灣高山茶（禮盒）"}',
    '{"ItemName":"手工餅乾 A+B! *特價* (50%) ~組合~ \'經典\'&限定/款"}',
    '{"emoji":"雪花","note":"全形　空白"}',
    JSON.stringify({ Items: [{ ItemSeq: 1, ItemName: "咖啡豆 半磅", ItemPrice: 380.5 }] })
  ];
  for (const n of [15, 16, 17, 31, 32, 33, 47, 48]) {
    // JSON 原文剛好 n 個 UTF-8 位元組（任務指定的 JSON 邊界長度）
    const cand = '"' + "x".repeat(n - 2) + '"';
    assert.strictEqual(Buffer.byteLength(cand), n);
    vectors.push(cand);
    // URL Encode 後剛好 n 個位元組的 JSON 物件（若可組成）
    let s2 = null;
    for (let k = 0; k < 200 && !s2; k++) for (const tail of ["", " ", "  "]) {
      const c = '{"a":"' + "x".repeat(k) + tail + '"}';
      if (!s2 && Buffer.byteLength(refUrlEncode(c, true)) === n) s2 = c;
    }
    if (s2) vectors.push(s2);
    // URL Encode 後剛好 n 個位元組的 JSON 字串值（"x…"；引號編成 %22）
    for (let k = 0; k < 200; k++) for (const tail of ["", " ", "  ", "!", "!!"]) {
      const c = '"' + "x".repeat(k) + tail + '"';
      if (C.parseJson(c).ok && Buffer.byteLength(refUrlEncode(c, true)) === n && !vectors.includes(c)) s2 = s2 || c;
    }
    if (s2 && !vectors.includes(s2)) vectors.push(s2);
  }
  await t("encrypt matches Node crypto bit-for-bit, " + vectors.length + " vectors (incl. boundaries)", async () => {
    for (const v of vectors) for (const up of [true, false]) {
      const r = await C.ecInvEncrypt(v, KEY, IV, up);
      assert.ok(r.ok, JSON.stringify(r.errors));
      assert.strictEqual(r.encodedBytes, Buffer.byteLength(refUrlEncode(v, up)));
      assert.strictEqual(r.data, refEncrypt(v, KEY, IV, up), v);
    }
  });
  await t("boundary vectors cover JSON lengths and encoded lengths 15/16/17/31/32", () => {
    const raw = vectors.map(v => Buffer.byteLength(v));
    for (const n of [15, 16, 17, 31, 32]) assert.ok(raw.includes(n), "missing raw " + n);
    const lens = vectors.map(v => Buffer.byteLength(refUrlEncode(v, true)));
    for (const n of [15, 16, 17, 31, 32]) assert.ok(lens.includes(n), "missing encoded " + n);
  });
  await t("PKCS7 padding: exact block adds a full 16-byte pad block", async () => {
    for (const v of vectors) {
      const r = await C.ecInvEncrypt(v, KEY, IV, true);
      const expect = (Math.floor(r.encodedBytes / 16) + 1) * 16;
      assert.strictEqual(r.cipherBytes, expect);
      assert.strictEqual(r.padBytes, expect - r.encodedBytes);
    }
  });
  await t("round-trip encrypt -> decrypt restores original JSON and pretty prints", async () => {
    for (const v of vectors) {
      const e = await C.ecInvEncrypt(v, KEY, IV, true);
      const d = await C.ecInvDecrypt(e.data, KEY, IV);
      assert.ok(d.ok, JSON.stringify(d.errors));
      assert.strictEqual(d.text, v);
      assert.strictEqual(d.json, true);
      assert.deepStrictEqual(JSON.parse(d.pretty), JSON.parse(v));
      assert.strictEqual(refDecrypt(e.data, KEY, IV), v);
    }
  });
  await t("decrypt of non-JSON plaintext still returns raw URL-decoded text", async () => {
    const c = crypto.createCipheriv("aes-128-cbc", Buffer.from(KEY), Buffer.from(IV));
    const data = Buffer.concat([c.update(Buffer.from(refUrlEncode("not json %text", true))), c.final()]).toString("base64");
    const d = await C.ecInvDecrypt(data, KEY, IV);
    assert.ok(d.ok); assert.strictEqual(d.json, false); assert.strictEqual(d.text, "not json %text"); assert.strictEqual(d.pretty, "");
  });
  await t("bad key/IV lengths rejected", async () => {
    for (const [k, iv] of [["short", IV], [KEY, "short"], ["", IV], [KEY, KEY + "x"], ["台灣".repeat(3), IV]]) {
      const e = await C.ecInvEncrypt("{}", k, iv, true);
      assert.strictEqual(e.ok, false); assert.ok(e.errors.length);
      const d = await C.ecInvDecrypt("AAAA", k, iv);
      assert.strictEqual(d.ok, false); assert.ok(d.errors.length);
    }
  });
  await t("invalid JSON rejected before encryption", async () => {
    for (const bad of ["", "{", '{"a":}', "[1,]"]) {
      const e = await C.ecInvEncrypt(bad, KEY, IV, true);
      assert.strictEqual(e.ok, false, bad);
    }
  });
  await t("bad Base64 / bad padding / wrong key rejected", async () => {
    const good = (await C.ecInvEncrypt('{"a":1}', KEY, IV, true)).data;
    for (const bad of ["", "!!!!", "abc", good.slice(0, -3), "QUJD", good.replace(/\+/g, "-").replace(/\//g, "_") + "@@"]) {
      const d = await C.ecInvDecrypt(bad, KEY, IV);
      assert.strictEqual(d.ok, false, "should fail: " + bad);
    }
    const wrongKey = await C.ecInvDecrypt(good, "aaaaaaaaaaaaaaaa", IV);
    assert.strictEqual(wrongKey.ok, false);
    // 竄改最後一個密文區塊
    const buf = Buffer.from(good, "base64"); buf[buf.length - 1] ^= 0xff;
    const tam = await C.ecInvDecrypt(buf.toString("base64"), KEY, IV);
    assert.strictEqual(tam.ok, false);
  });

  // ---------- 台灣 5% 營業稅 ----------
  const y = c => c / 100;
  await t("untaxed -> taxed", () => {
    const cases = [[0, 0, 0], [1000, 50, 1050], [10, 1, 11], [9, 0, 9], [30, 2, 32], [100, 5, 105], [1999, 100, 2099], [1, 0, 1]];
    for (const [u, tax, g] of cases) {
      const r = C.vatSingle(String(u), "untaxed");
      assert.ok(r.ok); assert.deepStrictEqual([y(r.untaxed), y(r.tax), y(r.taxed)], [u, tax, g], "untaxed " + u);
    }
  });
  await t("taxed -> untaxed", () => {
    const cases = [[1050, 1000, 50], [100, 95, 5], [105, 100, 5], [1, 1, 0], [11, 10, 1], [525, 500, 25]];
    for (const [g, u, tax] of cases) {
      const r = C.vatSingle(String(g), "taxed");
      assert.ok(r.ok); assert.deepStrictEqual([y(r.untaxed), y(r.tax), y(r.taxed)], [u, tax, g], "taxed " + g);
    }
  });
  await t("fractional taxed amounts keep nonnegative tax and recompose", () => {
    for (const modeFn of [["single", (v) => C.vatSingle(v, "taxed")], ["allow", (v) => C.vatAllowance(v, "taxed")]]) {
      const r = modeFn[1]("0.60");
      assert.ok(r.ok, modeFn[0]);
      assert.ok(r.untaxed >= 0 && r.tax >= 0, modeFn[0] + " negative component");
      assert.strictEqual(r.untaxed + r.tax, r.taxed);
      assert.strictEqual(r.taxed, 60);
    }
    const o = C.vatOrder([{ name: "a", qty: "1", price: "0.60", tax: "taxed" }], { mode: "taxed" });
    assert.ok(o.ok, JSON.stringify(o.errors));
    assert.ok(o.items[0].untaxed >= 0 && o.items[0].tax >= 0);
    assert.strictEqual(o.items[0].untaxed + o.items[0].tax, o.items[0].taxed);
  });
  await t("independent half-up reference for 0..20000 (both directions)", () => {
    const hu = (num, den) => Math.floor((2 * num + den) / (2 * den)); // 以分數精確計算，避免浮點
    for (let n = 0; n <= 20000; n++) {
      const a = C.vatSingle(String(n), "untaxed");
      assert.strictEqual(y(a.tax), hu(n * 5, 100));
      const b = C.vatSingle(String(n), "taxed");
      assert.strictEqual(y(b.untaxed), hu(n * 100, 105));
      assert.strictEqual(b.untaxed + b.tax, b.taxed);
    }
  });
  await t("thousands separators and decimals accepted; invalid input rejected", () => {
    assert.strictEqual(y(C.vatSingle("1,000", "untaxed").taxed), 1050);
    assert.ok(C.vatSingle("10.50", "untaxed").ok);
    for (const bad of ["", "-1", "abc", "1.234", "1e3", "١٢"]) assert.strictEqual(C.vatSingle(bad, "untaxed").ok, false, bad);
  });
  await t("allowance (折讓) taxed and untaxed modes", () => {
    const a = C.vatAllowance("525", "taxed");
    assert.deepStrictEqual([y(a.untaxed), y(a.tax), y(a.taxed)], [500, 25, 525]);
    const b = C.vatAllowance("500", "untaxed");
    assert.deepStrictEqual([y(b.untaxed), y(b.tax), y(b.taxed)], [500, 25, 525]);
    assert.strictEqual(C.vatAllowance("", "taxed").ok, false);
  });
  await t("multi-item + order discount allocation, remainder to last row", () => {
    const o = C.vatOrder([{ name: "筆記本", qty: "1", price: "30" }, { name: "原子筆", qty: "1", price: "30" }, { name: "資料夾", qty: "1", price: "30" }], { discount: "5", remainderTo: "last" });
    assert.ok(o.ok, JSON.stringify(o.errors));
    assert.deepStrictEqual(o.items.map(i => y(i.discountShare)), [1, 1, 3]);
    assert.strictEqual(o.remainderIndex, 3);
    assert.strictEqual(y(o.remainder), 2);
    assert.deepStrictEqual(o.items.map(i => y(i.net)), [29, 29, 27]);
    assert.strictEqual(o.items.reduce((a, i) => a + i.discountShare, 0), o.discount);
  });
  await t("remainder to largest row", () => {
    const o = C.vatOrder([{ name: "a", qty: "1", price: "100" }, { name: "b", qty: "1", price: "50" }, { name: "c", qty: "1", price: "10" }], { discount: "7", remainderTo: "largest" });
    assert.ok(o.ok);
    assert.strictEqual(o.remainderIndex, 1);
    assert.strictEqual(o.items.reduce((a, i) => a + i.discountShare, 0), 700);
  });
  await t("small equal lines keep full discount after remainder cap", () => {
    for (const rem of ["last", "largest"]) {
      const o = C.vatOrder([{ price: "1" }, { price: "1" }, { price: "1" }], { discount: "2", remainderTo: rem });
      assert.ok(o.ok, rem + " " + JSON.stringify(o.errors));
      assert.strictEqual(o.items.reduce((a, i) => a + i.discountShareBasis, 0), 200);
      assert.strictEqual(o.sum.discount, 200);
      assert.strictEqual(o.sum.net, 100);
      o.items.forEach(i => assert.ok(i.discountShare <= i.gross));
      assert.strictEqual(o.remainderRedistributed, true);
    }
    const bad = C.vatOrder([{ price: "0.40" }, { price: "0.40" }, { price: "0.40" }], { discount: "1" });
    assert.strictEqual(bad.ok, false);
  });
  await t("1-dollar rounding difference detected", () => {
    const o = C.vatOrder([{ name: "a", qty: "1", price: "30" }, { name: "b", qty: "1", price: "30" }, { name: "c", qty: "1", price: "30" }], { discount: "5" });
    assert.strictEqual(o.hasDiff, true);
    assert.strictEqual(y(o.sum.untaxed), 85); assert.strictEqual(y(o.sum.tax), 3); assert.strictEqual(y(o.sum.taxed), 88);
    assert.strictEqual(y(o.back.untaxed), 84); assert.strictEqual(y(o.back.tax), 4);
    const same = C.vatOrder([{ name: "a", qty: "2", price: "630" }, { name: "b", qty: "3", price: "105" }, { name: "運費", qty: "1", price: "80" }], {});
    assert.ok(same.ok); assert.strictEqual(same.hasDiff, false, JSON.stringify(same.diff));
    assert.strictEqual(y(same.sum.untaxed), 1655);
  });
  await t("taxed-basis items and quantity multiplication", () => {
    const o = C.vatOrder([{ name: "b", qty: "2", price: "210" }, { name: "c", qty: "1.5", price: "100" }], { mode: "taxed" });
    assert.ok(o.ok, JSON.stringify(o.errors));
    assert.deepStrictEqual(o.items.map(i => y(i.gross)), [420, 150]);
    assert.deepStrictEqual(o.items.map(i => y(i.untaxed)), [400, 143]);
    assert.deepStrictEqual(o.items.map(i => y(i.tax)), [20, 7]);
  });
  await t("mixed taxed/untaxed rows", () => {
    const o = C.vatOrder([{ name: "A", qty: "1", price: "300", tax: "untaxed" }, { name: "B", qty: "2", price: "210", tax: "taxed" }, { name: "C", qty: "1", price: "99", tax: "taxed" }], { discount: "50" });
    assert.ok(o.ok, JSON.stringify(o.errors));
    assert.strictEqual(o.mixed, true);
    assert.strictEqual(o.items.reduce((a, i) => a + i.discountShareBasis, 0), 5000);
  });
  await t("order input errors", () => {
    assert.strictEqual(C.vatOrder([], {}).ok, false);
    assert.strictEqual(C.vatOrder([{ name: "", qty: "", price: "" }], {}).ok, false);
    assert.strictEqual(C.vatOrder([{ name: "a", qty: "x", price: "10" }], {}).ok, false);
    assert.strictEqual(C.vatOrder([{ name: "a", qty: "1", price: "-5" }], {}).ok, false);
    assert.strictEqual(C.vatOrder([{ name: "a", qty: "1", price: "10" }], { discount: "11" }).ok, false);
    assert.strictEqual(C.vatOrder([{ name: "a", qty: "1", price: "10" }], { discount: "1.5" }).ok, false);
    const blank = C.vatOrder([{ name: "a", qty: "", price: "100" }, { name: "", qty: "", price: "" }], {});
    assert.ok(blank.ok); assert.strictEqual(blank.items.length, 1); assert.strictEqual(blank.items[0].qty, "1");
  });
  await t("CSV export: BOM, escaping, formula-injection protection", () => {
    const o = C.vatOrder([{ name: "=cmd|'/c calc'!A1", qty: "1", price: "100" }, { name: "+SUM(1)", qty: "1", price: "10" },
      { name: "-2+3", qty: "1", price: "10" }, { name: "@x", qty: "1", price: "10" }, { name: '含,逗號"引號', qty: "1", price: "10" }], {});
    assert.ok(o.ok);
    const csv = C.vatOrderCsv(o);
    assert.strictEqual(csv.charCodeAt(0), 0xFEFF);
    assert.ok(csv.includes(",'=cmd|'/c calc'!A1,"));
    assert.ok(csv.includes(",'+SUM(1),"));
    assert.ok(csv.includes(",'-2+3,"));
    assert.ok(csv.includes(",'@x,"));
    assert.ok(csv.includes('"含,逗號""引號"'));
    assert.ok(csv.includes("\r\n"));
    assert.strictEqual(C.vatCsvCell("\tx"), "'\tx");
    assert.strictEqual(C.vatOrderCsv(null), "");
  });

  // ---------- 靜態整合 ----------
  await t("site.json registers both tools; build and UI wiring present", () => {
    const site = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "site.json"), "utf8"));
    const slugs = site.tools.map(x => x.slug);
    assert.ok(slugs.includes("ecpay-einvoice-crypto"));
    assert.ok(slugs.includes("taiwan-vat-calculator"));
    const build = fs.readFileSync(path.join(__dirname, "..", "build.py"), "utf8");
    assert.ok(build.includes("toolpages.ecinv_widget") && build.includes("toolpages.vat_widget"));
    assert.ok(build.includes("tooldocs.ecinv_docs") && build.includes("tooldocs.vat_docs"));
    const ui = fs.readFileSync(path.join(__dirname, "..", "static", "tool-ui.js"), "utf8");
    assert.ok(ui.includes("ecinv: initEcInv") && ui.includes("vat: initVat"));
    assert.ok(fs.readFileSync(path.join(__dirname, "..", "sitekit", "toolpages.py"), "utf8").includes("公開測試用金鑰，請勿貼入正式環境密鑰"));
  });

  console.log("\n" + passed + " passed, " + failed + " failed");
  process.exit(failed ? 1 : 0);
})();
