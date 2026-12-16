/**
 * Phase 5A 核心演算法單元測試（Node 18+，使用全域 crypto.subtle）
 * 官方向量來源：
 * - CheckMacValue：https://developers.ecpay.com.tw/2902/ （查閱 2026-03-16）
 * - AES：https://developers.ecpay.com.tw/7958/ （查閱 2026-03-16）
 * 用法：node qa/tool-core-test.js
 */
"use strict";
const assert = require("assert");
const path = require("path");
const C = require(path.join(__dirname, "..", "static", "tool-core.js"));

let failed = 0;
async function t(name, fn) {
  try {
    await fn();
    console.log("PASS", name);
  } catch (e) {
    failed++;
    console.log("FAIL", name, e && e.message ? e.message : e);
  }
}

const CMV_KEY = "pwFHCqoQZGmho4w6";
const CMV_IV = "EkRm7iFT261dpevs";
const CMV_PARAMS = [
  ["TradeDesc", "促銷方案"], ["PaymentType", "aio"], ["MerchantTradeDate", "2023/03/12 15:30:23"],
  ["MerchantTradeNo", "ecpay20230312153023"], ["MerchantID", "3002607"],
  ["ReturnURL", "https://www.ecpay.com.tw/receive.php"], ["ItemName", "Apple iphone 15"],
  ["TotalAmount", "30000"], ["ChoosePayment", "ALL"], ["EncryptType", "1"],
];
const CMV_MAC = "6C51C9E6888DE861FD62FB1DD17029FC742634498FD813DC43D4243B5685B840";
const AES_KEY = "ejCk326UnaZWKisg";
const AES_IV = "q9jcZX8Ib9LM8wYk";
const AES_PLAIN = '{"Name":"Test","ID":"A123456789"}';
const AES_UPPER = "uvI4yrErM37XNQkXGAgRgJAgHn2t72jahaMZzYhWL1HmvH4WV18VJDP2i9pTbC+tby5nxVExLLFyAkbjbS2Dvg==";
const AES_LOWER = "ZD/z07UvdmL3aYz0tsVo+bFXF5VldNcns6ezyfea777KOmLiizrUNDYe+v1bh2QTT4AySf1NICgXxWXB6f7c6A==";

(async () => {
  assert.ok(C.hasWebCrypto(), "Web Crypto required");

  await t("CMV official vector", async () => {
    const params = CMV_PARAMS.map(([k, v]) => ({ key: k, value: v }));
    const r = await C.checkMacValue(params, CMV_KEY, CMV_IV);
    assert.strictEqual(r.ok, true);
    assert.strictEqual(r.checkMacValue, CMV_MAC);
  });

  await t("CMV param order independence", async () => {
    const shuffled = CMV_PARAMS.slice().reverse().map(([k, v]) => ({ key: k, value: v }));
    const r = await C.checkMacValue(shuffled, CMV_KEY, CMV_IV);
    assert.strictEqual(r.checkMacValue, CMV_MAC);
  });

  await t("CMV excludes existing CheckMacValue", async () => {
    const params = CMV_PARAMS.map(([k, v]) => ({ key: k, value: v }));
    params.push({ key: "CheckMacValue", value: "DEADBEEF" });
    const r = await C.checkMacValue(params, CMV_KEY, CMV_IV);
    assert.strictEqual(r.checkMacValue, CMV_MAC);
    assert.strictEqual(r.excluded.length, 1);
  });

  await t("CMV Chinese and special chars in TradeDesc already covered; URL safe chars", async () => {
    const params = [
      { key: "MerchantID", value: "3002607" },
      { key: "ItemName", value: "A B+C%D(E)*F!.-_~" },
      { key: "EncryptType", value: "1" },
    ];
    const r = await C.checkMacValue(params, CMV_KEY, CMV_IV);
    assert.ok(r.ok);
    assert.ok(r.encoded.includes("A+B%2bC%25D(E)*F!.-_")); // space->+, +->%2b, %->%25; !*().-_ unencoded; ~ encoded as %7e
    assert.ok(!r.encoded.includes("%21")); // ! must stay
  });

  await t("CMV empty string value kept", async () => {
    const params = [
      { key: "MerchantID", value: "3002607" },
      { key: "Remark", value: "" },
      { key: "EncryptType", value: "1" },
    ];
    const r = await C.checkMacValue(params, CMV_KEY, CMV_IV);
    assert.ok(r.ok);
    assert.ok(r.joined.includes("Remark="));
  });

  await t("CMV leading zero preserved", async () => {
    const params = [
      { key: "MerchantID", value: "3002607" },
      { key: "StoreID", value: "00123" },
      { key: "EncryptType", value: "1" },
    ];
    const r = await C.checkMacValue(params, CMV_KEY, CMV_IV);
    assert.ok(r.joined.includes("StoreID=00123"));
  });

  await t("CMV duplicate key error", async () => {
    const r = await C.checkMacValue(
      [{ key: "A", value: "1" }, { key: "A", value: "2" }],
      CMV_KEY, CMV_IV
    );
    assert.strictEqual(r.ok, false);
    assert.ok(r.errors.some((e) => /重複/.test(e)));
  });

  await t("CMV JSON / table / form consistency", async () => {
    const obj = {};
    CMV_PARAMS.forEach(([k, v]) => { obj[k] = v; });
    const j = C.paramsFromJson(JSON.stringify(obj));
    const rows = C.paramsFromRows(CMV_PARAMS.map(([k, v]) => ({ key: k, value: v })));
    const form = C.paramsFromForm(CMV_PARAMS.map(([k, v]) =>
      C.invoiceUrlEncode(k, true) + "=" + C.invoiceUrlEncode(v, true)).join("&"));
    assert.strictEqual(j.errors.length, 0);
    assert.strictEqual(rows.errors.length, 0);
    assert.strictEqual(form.errors.length, 0);
    const a = await C.checkMacValue(j.params, CMV_KEY, CMV_IV);
    const b = await C.checkMacValue(rows.params, CMV_KEY, CMV_IV);
    const c = await C.checkMacValue(form.params, CMV_KEY, CMV_IV);
    assert.strictEqual(a.checkMacValue, CMV_MAC);
    assert.strictEqual(b.checkMacValue, CMV_MAC);
    assert.strictEqual(c.checkMacValue, CMV_MAC);
  });

  await t("CMV verify match / mismatch", async () => {
    assert.strictEqual(C.compareCheckMac(CMV_MAC, CMV_MAC).status, "match");
    assert.strictEqual(C.compareCheckMac(CMV_MAC, CMV_MAC.toLowerCase()).status, "match");
    assert.strictEqual(C.compareCheckMac(CMV_MAC, "00".repeat(32)).status, "mismatch");
  });

  await t("AES official upper encrypt", async () => {
    const r = await C.aesEncrypt(AES_PLAIN, AES_KEY, AES_IV, true);
    assert.strictEqual(r.ok, true);
    assert.strictEqual(r.data, AES_UPPER);
    assert.strictEqual(r.encoded, "%7B%22Name%22%3A%22Test%22%2C%22ID%22%3A%22A123456789%22%7D");
  });

  await t("AES official lower encrypt", async () => {
    const r = await C.aesEncrypt(AES_PLAIN, AES_KEY, AES_IV, false);
    assert.strictEqual(r.ok, true);
    assert.strictEqual(r.data, AES_LOWER);
    assert.strictEqual(r.encoded, "%7b%22Name%22%3a%22Test%22%2c%22ID%22%3a%22A123456789%22%7d");
  });

  await t("AES official decrypt both vectors", async () => {
    for (const cipher of [AES_UPPER, AES_LOWER]) {
      const r = await C.aesDecrypt(cipher, AES_KEY, AES_IV);
      assert.strictEqual(r.ok, true);
      assert.strictEqual(r.text, AES_PLAIN);
      assert.strictEqual(r.json, true);
    }
  });

  await t("AES Chinese JSON round-trip", async () => {
    const plain = '{"ItemName":"促銷方案","Amt":"100"}';
    const enc = await C.aesEncrypt(plain, AES_KEY, AES_IV, true);
    const dec = await C.aesDecrypt(enc.data, AES_KEY, AES_IV);
    assert.strictEqual(dec.text, plain);
  });

  await t("AES nested JSON and leading-zero string", async () => {
    const plain = '{"Outer":{"Code":"00123","Items":[1,2]},"Note":"a b+c%"}';
    const enc = await C.aesEncrypt(plain, AES_KEY, AES_IV, true);
    const dec = await C.aesDecrypt(enc.data, AES_KEY, AES_IV);
    assert.strictEqual(dec.text, plain);
  });

  await t("AES wrong key length rejected", async () => {
    const r = await C.aesEncrypt(AES_PLAIN, "short", AES_IV, true);
    assert.strictEqual(r.ok, false);
    assert.ok(r.errors.some((e) => /16 個位元組/.test(e)));
  });

  await t("AES invalid base64", async () => {
    const r = await C.aesDecrypt("%%%not-base64%%%", AES_KEY, AES_IV);
    assert.strictEqual(r.ok, false);
  });

  await t("AES wrong key decrypt fails padding", async () => {
    const r = await C.aesDecrypt(AES_UPPER, "aaaaaaaaaaaaaaaa", AES_IV);
    assert.strictEqual(r.ok, false);
    assert.strictEqual(r.stage, "padding");
  });

  await t("AES non-JSON plaintext decrypt still returns text", async () => {
    const enc = await C.aesEncrypt('"just-a-string"', AES_KEY, AES_IV, true);
    // encrypt allows non-object with warning; use raw encrypt via invoice encode path:
    // Actually aesEncrypt requires valid JSON. Encrypt a JSON string value root:
    assert.ok(enc.ok);
    const dec = await C.aesDecrypt(enc.data, AES_KEY, AES_IV);
    assert.strictEqual(dec.ok, true);
    assert.strictEqual(dec.json, true);
    assert.strictEqual(dec.text, '"just-a-string"');
  });

  await t("percentCase only touches hex digits in escapes", async () => {
    const up = C.invoiceUrlEncode('{"A":"Test"}', true);
    const lo = C.invoiceUrlEncode('{"A":"Test"}', false);
    assert.ok(/%[0-9A-F]{2}/.test(up));
    assert.ok(/%[0-9a-f]{2}/.test(lo));
    assert.ok(up.includes("Test") && lo.includes("Test"));
    assert.ok(!lo.includes("%7B") && up.includes("%7B"));
  });

  await t("ecpayUrlEncode space and specials (.NET ecpay)", async () => {
    assert.strictEqual(C.ecpayUrlEncode("a b"), "a+b");
    assert.strictEqual(C.ecpayUrlEncode("!"), "!");
    assert.strictEqual(C.ecpayUrlEncode("*"), "*");
    assert.strictEqual(C.ecpayUrlEncode("("), "(");
    assert.strictEqual(C.ecpayUrlEncode(")"), ")");
    assert.strictEqual(C.ecpayUrlEncode("'"), "%27");
    assert.strictEqual(C.ecpayUrlEncode("~"), "%7e");
    // URLSearchParams 會編碼 ! * ( )；綠界 .NET 規則不會
    assert.notStrictEqual(C.ecpayUrlEncode("!*()"), new URLSearchParams({ x: "!*()" }).toString().slice(2));
    assert.notStrictEqual(C.ecpayUrlEncode("~"), encodeURIComponent("~")); // encodeURIComponent 保留 ~，綠界要 %7e
  });

  console.log(failed ? "\n" + failed + " FAILED" : "\nALL PASS");
  process.exit(failed ? 1 : 0);
})();
