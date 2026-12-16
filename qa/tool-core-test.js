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

  // ---------- Phase 5B：藍新 TradeInfo / TradeSha（官方 MPG_1.1.1 範例）----------
  const NP_KEY = "12345678901234567890123456789012";
  const NP_IV = "1234567890123456";
  const NP_PARAMS = [
    ["MerchantID", "3430112"], ["RespondType", "JSON"], ["TimeStamp", "1485232229"],
    ["Version", "1.4"], ["MerchantOrderNo", "S_1485232229"], ["Amt", "40"], ["ItemDesc", "UnitTest"],
  ];
  const NP_TRADEINFO = "ff91c8aa01379e4de621a44e5f11f72e4d25bdb1a18242db6cef9ef07d80b0165e476fd1d9acaa53170272c82d122961e1a0700a7427cfa1cf90db7f6d6593bbc93102a4d4b9b66d9974c13c31a7ab4bba1d4e0790f0cbbbd7ad64c6d3c8012a601ceaa808bff70f94a8efa5a4f984b9d41304ffd879612177c622f75f4214fa";
  const NP_TRADESHA = "EA0A6CC37F40C1EA5692E7CBB8AE097653DF3E91365E6A9CD7E91312413C7BB8";

  await t("TradeInfo official encrypt vector (MPG_1.1.1)", async () => {
    const params = NP_PARAMS.map(([k, v]) => ({ key: k, value: v }));
    const r = await C.tradeInfoEncrypt(params, NP_KEY, NP_IV);
    assert.strictEqual(r.ok, true);
    assert.strictEqual(r.tradeInfo, NP_TRADEINFO);
    assert.strictEqual(r.query, "MerchantID=3430112&RespondType=JSON&TimeStamp=1485232229&Version=1.4&MerchantOrderNo=S_1485232229&Amt=40&ItemDesc=UnitTest");
  });

  await t("TradeInfo official decrypt vector", async () => {
    const r = await C.tradeInfoDecrypt(NP_TRADEINFO, NP_KEY, NP_IV);
    assert.strictEqual(r.ok, true);
    assert.ok(r.form);
    assert.strictEqual(r.form.find((p) => p.key === "Amt").value, "40");
    assert.strictEqual(r.text.includes("ItemDesc=UnitTest"), true);
  });

  await t("TradeInfo round-trip with Chinese and specials", async () => {
    const params = [
      { key: "MerchantID", value: "3430112" },
      { key: "ItemDesc", value: "促銷方案 A+B 測試" },
      { key: "Amt", value: "100" },
    ];
    const enc = await C.tradeInfoEncrypt(params, NP_KEY, NP_IV);
    assert.ok(enc.ok);
    const dec = await C.tradeInfoDecrypt(enc.tradeInfo, NP_KEY, NP_IV);
    assert.ok(dec.ok);
    assert.strictEqual(dec.form.find((p) => p.key === "ItemDesc").value, "促銷方案 A+B 測試");
  });

  await t("TradeInfo rejects wrong key length", async () => {
    const r = await C.tradeInfoEncrypt([{ key: "A", value: "1" }], "short", NP_IV);
    assert.strictEqual(r.ok, false);
    assert.ok(r.errors.some((e) => /32 個位元組/.test(e)));
  });

  await t("TradeInfo rejects corrupt hex / bad padding", async () => {
    const badHex = await C.tradeInfoDecrypt("zz", NP_KEY, NP_IV);
    assert.strictEqual(badHex.ok, false);
    const odd = await C.tradeInfoDecrypt("abc", NP_KEY, NP_IV);
    assert.strictEqual(odd.ok, false);
    const garbled = await C.tradeInfoDecrypt("00".repeat(32), NP_KEY, NP_IV);
    assert.strictEqual(garbled.ok, false);
  });

  await t("TradeInfo does not reorder params", async () => {
    const params = [
      { key: "Zed", value: "1" },
      { key: "Alpha", value: "2" },
    ];
    const r = await C.tradeInfoEncrypt(params, NP_KEY, NP_IV);
    assert.ok(r.query.startsWith("Zed=1&Alpha=2"));
  });

  await t("TradeSha official vector", async () => {
    const r = await C.tradeSha(NP_TRADEINFO, NP_KEY, NP_IV);
    assert.strictEqual(r.ok, true);
    assert.strictEqual(r.tradeSha, NP_TRADESHA);
  });

  await t("TradeSha verify match / mismatch / case of TradeInfo preserved", async () => {
    const upperInfo = NP_TRADEINFO.toUpperCase();
    const a = await C.tradeSha(NP_TRADEINFO, NP_KEY, NP_IV);
    const b = await C.tradeSha(upperInfo, NP_KEY, NP_IV);
    assert.notStrictEqual(a.tradeSha, b.tradeSha); // 大小寫不同 → 簽章不同；不得自動改寫
    assert.strictEqual(C.compareTradeSha(a.tradeSha, NP_TRADESHA).status, "match");
    assert.strictEqual(C.compareTradeSha(a.tradeSha, "00".repeat(32)).status, "mismatch");
    assert.strictEqual(C.compareTradeSha(a.tradeSha, a.tradeSha.toLowerCase()).status, "match");
  });

  await t("TradeSha wrong key differs", async () => {
    const a = await C.tradeSha(NP_TRADEINFO, NP_KEY, NP_IV);
    const b = await C.tradeSha(NP_TRADEINFO, "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", NP_IV);
    assert.ok(a.ok && b.ok);
    assert.notStrictEqual(a.tradeSha, b.tradeSha);
  });

  // ---------- 電子發票封包 ----------
  await t("Invoice Issue packet: Data decrypts to original JSON; no network", async () => {
    const data = {
      MerchantID: "2000132",
      RelateNumber: "TEST20261216001",
      CustomerName: "測試",
      CustomerAddr: "台北市測試路1號",
      CustomerEmail: "test@example.com",
      CustomerPhone: "",
      CustomerIdentifier: "",
      ClearanceMark: "",
      Print: "1",
      Donation: "0",
      LoveCode: "",
      CarrierType: "",
      CarrierNum: "",
      TaxType: "1",
      SalesAmount: 100,
      InvType: "07",
      vat: "1",
      Items: [
        { ItemSeq: 1, ItemName: "商品A", ItemCount: 1, ItemWord: "件", ItemPrice: 100, ItemAmount: 100 },
      ],
    };
    const dataJson = JSON.stringify(data);
    const r = await C.buildInvoiceIssueRequest({
      merchantId: "2000132", hashKey: AES_KEY, hashIV: AES_IV,
      dataJson, env: "stage", timestamp: 1525168923, urlEncodeUpper: true,
    });
    assert.strictEqual(r.ok, true);
    assert.strictEqual(r.endpoint, "https://einvoice-stage.ecpay.com.tw/B2CInvoice/Issue");
    assert.strictEqual(r.contentType, "application/json");
    assert.strictEqual(r.timestamp, 1525168923);
    assert.strictEqual(r.request.RqHeader.Timestamp, 1525168923);
    const dec = await C.aesDecrypt(r.dataCipher, AES_KEY, AES_IV);
    assert.strictEqual(dec.ok, true);
    assert.strictEqual(dec.text, dataJson);
  });

  await t("Invoice validation: donation + company ID conflict; amount mismatch warning", async () => {
    const bad = C.validateInvoiceData({
      MerchantID: "2000132", RelateNumber: "X", Print: "1", Donation: "1",
      CustomerIdentifier: "12345678", TaxType: "1", SalesAmount: 50, InvType: "07",
      Items: [{ ItemName: "a", ItemCount: 1, ItemWord: "件", ItemPrice: 100, ItemAmount: 100 }],
    });
    assert.ok(bad.errors.some((e) => /Donation/.test(e) || /統編/.test(e)));
    assert.ok(bad.warnings.some((e) => /SalesAmount/.test(e) || /加總/.test(e)));
    assert.ok(bad.uncovered.length >= 1);
  });

  // ---------- Webhook ----------
  await t("Webhook parse JSON / form / duplicate / XSS payload as text", async () => {
    const j = C.parseWebhookPayload('{"RtnCode":"1","CheckMacValue":"ABC"}', "auto");
    assert.ok(j.ok);
    assert.strictEqual(j.providerGuess, "ecpay");
    const f = C.parseWebhookPayload("Status=SUCCESS&TradeSha=EE&TradeInfo=aa", "auto");
    assert.ok(f.ok);
    assert.strictEqual(f.providerGuess, "newebpay");
    const dup = C.parseWebhookPayload("A=1&A=2", "form");
    assert.ok(dup.warnings.some((w) => /重複/.test(w)));
    const xss = C.parseWebhookPayload('<script>alert(1)</script>RtnCode=1&x=1', "form");
    // 表單解析可能失敗或當參數；重點是回傳文字而非 HTML 執行（執行層在 UI）
    assert.ok(xss.raw.indexOf("<script>") >= 0);
  });

  await t("Webhook without keys must not claim verified (compare helpers empty)", async () => {
    assert.strictEqual(C.compareCheckMac("AA", "").status, "empty");
    assert.strictEqual(C.compareTradeSha("AA", "").status, "empty");
  });

  // ---------- JSON Formatter（token 保留） ----------
  await t("formatJson preserves big int token and reports lossy", async () => {
    const src = '{"n":9007199254740993}';
    const f = C.formatJson(src, "  ");
    assert.ok(f.ok);
    assert.ok(f.text.indexOf("9007199254740993") >= 0);
    assert.ok(f.lossyNumbers && f.lossyNumbers.length >= 1);
  });

  await t("formatJson reports duplicate keys; minify works", async () => {
    const src = '{"a":1,"a":2}';
    const f = C.formatJson(src, "  ");
    assert.ok(f.ok);
    assert.ok(f.dupKeys && f.dupKeys.length >= 1);
    const m = C.minifyJson(src);
    assert.ok(m.ok);
    assert.ok(!/\n/.test(m.text));
  });

  // ---------- URL Encode／Decode ----------
  await t("urlcodec URI / form / ecpay / invoice Chinese spaces plus percent", async () => {
    const s = "促銷 A+B 100% #/?&=() 😀";
    const uri = C.urlCodecTransform("uri", "encode", s);
    assert.ok(uri.ok);
    const uriBack = C.urlCodecTransform("uri", "decode", uri.text);
    assert.strictEqual(uriBack.text, s);

    const form = C.urlCodecTransform("form", "encode", "a b+c");
    assert.ok(form.ok);
    assert.ok(form.text.indexOf("+") >= 0);
    assert.strictEqual(C.urlCodecTransform("form", "decode", form.text).text, "a b+c");

    const ec = C.urlCodecTransform("ecpay", "encode", "Hello World!");
    assert.ok(ec.ok);
    assert.ok(ec.text.indexOf("+") >= 0); // space -> +
    assert.ok(ec.text.indexOf("!") >= 0); // ! safe
    assert.strictEqual(C.urlCodecTransform("ecpay", "decode", ec.text).text, "Hello World!");

    const invU = C.urlCodecTransform("invoice", "encode", "測 試", { upper: true });
    const invL = C.urlCodecTransform("invoice", "encode", "測 試", { upper: false });
    assert.ok(invU.ok && invL.ok);
    assert.notStrictEqual(invU.text, invL.text);
    assert.strictEqual(C.urlCodecTransform("invoice", "decode", invU.text).text, "測 試");
  });

  await t("urlcodec illegal percent / empty / long", async () => {
    const bad = C.urlCodecTransform("uri", "decode", "a%G1");
    assert.strictEqual(bad.ok, false);
    const empty = C.urlCodecTransform("uri", "encode", "");
    assert.ok(empty.ok);
    assert.strictEqual(empty.text, "");
    const long = "x".repeat(10000);
    const r = C.urlCodecTransform("form", "encode", long);
    assert.ok(r.ok);
    assert.strictEqual(C.urlCodecTransform("form", "decode", r.text).text, long);
  });

  await t("form encode matches WHATWG URLSearchParams for ! ' ( ) ~ * space and ASCII punctuation", async () => {
    const whatwg = (s) => new URLSearchParams([["k", s]]).toString().slice(2);
    const samples = ["!", "'", "(", ")", "~", "*", "-", "_", ".", " ", "a b", "!'()~*", "Hello World!", "it's (ok) ~ 100%",
      "促銷 A+B #/?&=@:;,$[]{}<>\"\\^`|", "😀 test", "\n\t\r", ""];
    for (let c = 0x20; c < 0x7f; c++) samples.push(String.fromCharCode(c));
    for (const s of samples) {
      const r = C.urlCodecTransform("form", "encode", s);
      assert.ok(r.ok, "encode ok for " + JSON.stringify(s));
      assert.strictEqual(r.text, whatwg(s), "parity for " + JSON.stringify(s));
      assert.strictEqual(C.formUrlEncode(s), whatwg(s));
      assert.strictEqual(C.urlCodecTransform("form", "decode", r.text).text, s, "round-trip for " + JSON.stringify(s));
    }
    assert.strictEqual(C.formUrlEncode("!'()~"), "%21%27%28%29%7E");
    assert.strictEqual(C.formUrlEncode("a b"), "a+b");
    assert.strictEqual(C.formUrlEncode("a+b"), "a%2Bb");
  });

  await t("urlcodec rejects lone surrogates in every mode and direction", async () => {
    const bad = ["\uD800", "a\uDC00b", "x\uD83D", "\uDE00\uD83D"];
    for (const mode of ["uri", "form", "ecpay", "invoice"]) {
      for (const dir of ["encode", "decode"]) {
        for (const s of bad) {
          const r = C.urlCodecTransform(mode, dir, s);
          assert.strictEqual(r.ok, false, mode + "/" + dir + " should reject " + JSON.stringify(s));
          assert.strictEqual(r.text, "");
          assert.ok(r.errors.length === 1 && /代理字元/.test(r.errors[0]));
        }
      }
    }
    // 成對的代理字元（emoji）必須正常運作
    for (const mode of ["uri", "form", "ecpay", "invoice"]) {
      const enc = C.urlCodecTransform(mode, "encode", "😀");
      assert.ok(enc.ok, mode);
      assert.strictEqual(C.urlCodecTransform(mode, "decode", enc.text).text, "😀", mode);
    }
  });

  await t("urlcodec decode: illegal percent sequences and invalid UTF-8 are errors in every mode", async () => {
    const illegal = [
      "%", "%A", "a%", "100%", "%G1", "%1G", "%zz", "%%41", "% 41", "abc%2",
      "%FF", "%C0%AF", "%E4%B8", "%E4", "%80", "%ED%A0%80", // 孤立 continuation／過長編碼／截斷／UTF-8 編碼的代理字元
    ];
    for (const mode of ["uri", "form", "ecpay", "invoice"]) {
      for (const s of illegal) {
        const r = C.urlCodecTransform(mode, "decode", s);
        assert.strictEqual(r.ok, false, mode + " should reject " + JSON.stringify(s));
        assert.strictEqual(r.text, "", mode + " no partial output for " + JSON.stringify(s));
        assert.ok(r.errors.length === 1 && r.errors[0].length > 0);
      }
    }
    // 對照：合法輸入不得被誤判
    assert.strictEqual(C.urlCodecTransform("uri", "decode", "%E4%BD%A0").text, "你");
    assert.strictEqual(C.urlCodecTransform("form", "decode", "%E4%BD%A0+%E5%A5%BD").text, "你 好");
    assert.strictEqual(C.urlCodecTransform("uri", "decode", "a+b").text, "a+b"); // URI Component 不把 + 當空白
    assert.strictEqual(C.urlCodecTransform("ecpay", "decode", "a+b").text, "a b");
    assert.strictEqual(C.urlCodecTransform("invoice", "decode", "%e4%bd%a0").text, "你"); // 小寫十六進位亦合法
  });

  await t("urlcodec double-encoding: single decode does not undo double encode; each pass is reversible", async () => {
    const s = "50% 折扣 a+b";
    for (const mode of ["uri", "form", "ecpay", "invoice"]) {
      const once = C.urlCodecTransform(mode, "encode", s).text;
      const twice = C.urlCodecTransform(mode, "encode", once).text;
      assert.notStrictEqual(once, twice, mode + " double-encoded differs");
      assert.ok(twice.indexOf("%25") >= 0 || twice.indexOf("%25".toLowerCase()) >= 0, mode + " % re-encoded as %25");
      const back1 = C.urlCodecTransform(mode, "decode", twice).text;
      assert.strictEqual(back1, once, mode + " one decode returns first-level encoding, not plaintext");
      assert.notStrictEqual(back1, s);
      assert.strictEqual(C.urlCodecTransform(mode, "decode", back1).text, s, mode + " two decodes restore plaintext");
    }
  });

  await t("urlcodec encode: oversize input rejected without output", async () => {
    const r = C.urlCodecTransform("uri", "encode", "a".repeat(256 * 1024 + 1));
    assert.strictEqual(r.ok, false);
    assert.strictEqual(r.text, "");
    assert.strictEqual(C.urlCodecTransform("unknown", "encode", "a").ok, false);
  });

  console.log(failed ? "\n" + failed + " FAILED" : "\nALL PASS");
  process.exit(failed ? 1 : 0);
})();
