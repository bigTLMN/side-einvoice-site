/**
 * db27 CheckMacValue 官方向量（Node 18+）
 * SHA-256：https://developers.ecpay.com.tw/2902/
 * MD5：https://developers.ecpay.com.tw/7424/
 * 用法：node qa/db27_check.js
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

const SHA_KEY = "pwFHCqoQZGmho4w6";
const SHA_IV = "EkRm7iFT261dpevs";
const SHA_PARAMS = [
  ["TradeDesc", "促銷方案"], ["PaymentType", "aio"], ["MerchantTradeDate", "2023/03/12 15:30:23"],
  ["MerchantTradeNo", "ecpay20230312153023"], ["MerchantID", "3002607"],
  ["ReturnURL", "https://www.ecpay.com.tw/receive.php"], ["ItemName", "Apple iphone 15"],
  ["TotalAmount", "30000"], ["ChoosePayment", "ALL"], ["EncryptType", "1"],
].map(([k, v]) => ({ key: k, value: v }));
const SHA_MAC = "6C51C9E6888DE861FD62FB1DD17029FC742634498FD813DC43D4243B5685B840";

const MD5_KEY = "XBERn1YOvpM9nfZc";
const MD5_IV = "h1ONHk4P4yqbl5LK";
const MD5_PARAMS = [
  ["MerchantID", "2000933"], ["MerchantTradeNo", "A20130312153023"],
  ["MerchantTradeDate", "2013/03/12 15:30:23"], ["LogisticsType", "CVS"],
  ["LogisticsSubType", "FAMIC2C"], ["GoodsAmount", "1000"], ["IsCollection", "N"],
  ["ServerReplyURL", "https://www.ecpay.com.tw/ServerReplyURL"],
  ["SenderName", "寄件者姓名"], ["ReceiverName", "收件者姓名"], ["ReceiverStoreID", "001779"],
].map(([k, v]) => ({ key: k, value: v }));
const MD5_MAC = "692FD6E2CDB539CCDB7206C76DC239AD";

(async () => {
  await t("SHA256 official vector (default)", async () => {
    assert.ok(C.hasWebCrypto(), "Web Crypto required for SHA-256");
    const r = await C.checkMacValue(SHA_PARAMS, SHA_KEY, SHA_IV);
    assert.strictEqual(r.ok, true, (r.errors || []).join(" "));
    assert.strictEqual(r.checkMacValue, SHA_MAC);
    assert.strictEqual(r.checkMacValue.length, 64);
  });

  await t("SHA256 official vector (explicit sha256)", async () => {
    const r = await C.checkMacValue(SHA_PARAMS, SHA_KEY, SHA_IV, "sha256");
    assert.strictEqual(r.ok, true, (r.errors || []).join(" "));
    assert.strictEqual(r.checkMacValue, SHA_MAC);
  });

  await t("MD5 official logistics vector", async () => {
    const r = await C.checkMacValue(MD5_PARAMS, MD5_KEY, MD5_IV, "md5");
    assert.strictEqual(r.ok, true, (r.errors || []).join(" "));
    assert.strictEqual(r.checkMacValue, MD5_MAC);
    assert.strictEqual(r.checkMacValue.length, 32);
  });

  await t("MD5 pure JS matches official hex", async () => {
    assert.strictEqual(typeof C.md5Hex, "function");
    assert.strictEqual(C.md5Hex("").toUpperCase(), "D41D8CD98F00B204E9800998ECF8427E");
  });

  await t("line-separated key=value and leading ?", async () => {
    assert.strictEqual(typeof C.paramsFromLines, "function");
    const lines = "?MerchantID=2000933\nMerchantTradeNo=A20130312153023";
    const p = C.paramsFromLines(lines);
    assert.strictEqual(p.errors.length, 0, p.errors.join(" "));
    assert.strictEqual(p.params.length, 2);
    assert.strictEqual(p.params[0].key, "MerchantID");
    assert.strictEqual(p.params[0].value, "2000933");
  });

  await t("form mode auto-detects newline-separated key=value", async () => {
    const text = "MerchantID=2000933\nGoodsAmount=1000";
    const p = C.paramsFromForm(text);
    assert.strictEqual(p.errors.length, 0, p.errors.join(" "));
    assert.strictEqual(p.params.length, 2);
    assert.strictEqual(p.params[1].key, "GoodsAmount");
    assert.strictEqual(p.params[1].value, "1000");
  });

  await t("line mode keeps ItemName=A&B as a single parameter", async () => {
    const p = C.paramsFromLines("ItemName=A&B", false);
    assert.strictEqual(p.errors.length, 0, p.errors.join(" "));
    assert.strictEqual(p.params.length, 1);
    assert.strictEqual(p.params[0].key, "ItemName");
    assert.strictEqual(p.params[0].value, "A&B");
  });

  await t("line mode keeps URL values that contain query &", async () => {
    const p = C.paramsFromLines("ReturnURL=https://www.ecpay.com.tw/receive.php?a=1&b=2", false);
    assert.strictEqual(p.errors.length, 0, p.errors.join(" "));
    assert.strictEqual(p.params.length, 1);
    assert.strictEqual(p.params[0].key, "ReturnURL");
    assert.strictEqual(p.params[0].value, "https://www.ecpay.com.tw/receive.php?a=1&b=2");
  });

  await t("line mode preserves trailing spaces in values", async () => {
    const p = C.paramsFromLines("ItemName=foo ", false);
    assert.strictEqual(p.errors.length, 0, p.errors.join(" "));
    assert.strictEqual(p.params.length, 1);
    assert.strictEqual(p.params[0].value, "foo ");
  });

  await t("line mode preserves leading spaces in values", async () => {
    const p = C.paramsFromLines("ItemName= foo", false);
    assert.strictEqual(p.errors.length, 0, p.errors.join(" "));
    assert.strictEqual(p.params.length, 1);
    assert.strictEqual(p.params[0].value, " foo");
  });

  await t("form mode newline detect still splits & within a line", async () => {
    const p = C.paramsFromForm("MerchantID=2000933&GoodsAmount=1000\nItemName=Apple");
    assert.strictEqual(p.errors.length, 0, p.errors.join(" "));
    assert.strictEqual(p.params.length, 3);
    assert.strictEqual(p.params[0].key, "MerchantID");
    assert.strictEqual(p.params[1].key, "GoodsAmount");
    assert.strictEqual(p.params[2].key, "ItemName");
  });

  const ISSUE_BASE = {
    kind: "issue", merchantId: "2000132", RelateNumber: "TESTORDER20261224",
    Print: "0", Donation: "0", TaxType: "2", SalesAmount: "100",
    InvType: "07", vat: "1",
    items: [{ ItemSeq: 1, ItemName: "出口商品", ItemCount: 1, ItemWord: "式", ItemPrice: 100, ItemTaxType: "2", ItemAmount: 100 }]
  };

  await t("TaxType=2 without ClearanceMark warns but still outputs JSON", async () => {
    const r = C.buildEinvoicePayload(ISSUE_BASE);
    assert.strictEqual(r.ok, true);
    assert.ok(r.warnings.some((w) => /ClearanceMark/.test(w)), r.warnings.join(" "));
    assert.ok(r.json);
    assert.strictEqual(Object.prototype.hasOwnProperty.call(r.data, "ClearanceMark"), false);
  });

  await t("TaxType=2 with ClearanceMark outputs the field", async () => {
    const r = C.buildEinvoicePayload(Object.assign({}, ISSUE_BASE, { ClearanceMark: "1" }));
    assert.strictEqual(r.ok, true);
    assert.strictEqual(r.data.ClearanceMark, "1");
    assert.ok(!r.warnings.some((w) => /ClearanceMark/.test(w)), r.warnings.join(" "));
    const keys = Object.keys(r.data);
    assert.ok(keys.indexOf("ClearanceMark") >= 0);
    assert.ok(Math.abs(keys.indexOf("ClearanceMark") - keys.indexOf("TaxType")) <= 2);
  });

  await t("TaxType=9 with ItemTaxType=2 without ClearanceMark warns", async () => {
    const r = C.buildEinvoicePayload(Object.assign({}, ISSUE_BASE, {
      TaxType: "9",
      items: [
        { ItemSeq: 1, ItemName: "應稅商品", ItemCount: 1, ItemWord: "式", ItemPrice: 50, ItemTaxType: "1", ItemAmount: 50 },
        { ItemSeq: 2, ItemName: "零稅商品", ItemCount: 1, ItemWord: "式", ItemPrice: 50, ItemTaxType: "2", ItemAmount: 50 }
      ]
    }));
    assert.ok(r.warnings.some((w) => /ClearanceMark/.test(w)), r.warnings.join(" "));
    assert.ok(r.json);
  });

  await t("MD5 verify length note uses 32", async () => {
    const cmp = C.compareCheckMac(MD5_MAC, "00".repeat(16), "md5");
    assert.strictEqual(cmp.status, "mismatch");
    const short = C.compareCheckMac(MD5_MAC, "ABCD", "md5");
    assert.ok(short.notes.some((n) => /32/.test(n)), short.notes.join(" "));
  });

  const ISSUE_CARRIER = Object.assign({}, ISSUE_BASE, {
    TaxType: "1", ClearanceMark: "", Print: "0", Donation: "0",
    items: [{ ItemSeq: 1, ItemName: "商品", ItemCount: 1, ItemWord: "式", ItemPrice: 100, ItemTaxType: "1", ItemAmount: 100 }]
  });

  await t("CarrierType=3 with blank CarrierNum warns but still outputs JSON", async () => {
    const r = C.buildEinvoicePayload(Object.assign({}, ISSUE_CARRIER, { CarrierType: "3", CarrierNum: "" }));
    assert.strictEqual(r.ok, true);
    assert.ok(r.warnings.some((w) => /CarrierType=3 時 CarrierNum 為必填/.test(w)), r.warnings.join(" "));
    assert.ok(r.json);
    assert.strictEqual(r.data.CarrierNum, "");
  });

  await t("CarrierType=2 with blank CarrierNum warns", async () => {
    const r = C.buildEinvoicePayload(Object.assign({}, ISSUE_CARRIER, { CarrierType: "2", CarrierNum: "   " }));
    assert.ok(r.warnings.some((w) => /CarrierType=2 時 CarrierNum 為必填/.test(w)), r.warnings.join(" "));
    assert.ok(r.json);
  });

  await t("CarrierType=1 with blank CarrierNum does not warn", async () => {
    const r = C.buildEinvoicePayload(Object.assign({}, ISSUE_CARRIER, { CarrierType: "1", CarrierNum: "" }));
    assert.ok(!r.warnings.some((w) => /CarrierNum/.test(w)), r.warnings.join(" "));
    assert.ok(r.json);
  });

  await t("blank SalesAmount is invalid and not coerced to 0", async () => {
    const r = C.buildEinvoicePayload(Object.assign({}, ISSUE_CARRIER, { SalesAmount: "   " }));
    assert.ok(r.warnings.some((w) => /SalesAmount 不是有效的數字/.test(w)), r.warnings.join(" "));
    assert.strictEqual(r.data.SalesAmount, "   ");
    assert.notStrictEqual(r.data.SalesAmount, 0);
    assert.ok(r.json.indexOf('"SalesAmount": "   "') >= 0, r.json);
  });

  await t("hex-like 0x10 amounts warn and stay strings", async () => {
    const r = C.buildEinvoicePayload(Object.assign({}, ISSUE_CARRIER, {
      SalesAmount: "0x10",
      items: [{ ItemSeq: 1, ItemName: "商品", ItemCount: "0x10", ItemWord: "式", ItemPrice: "0x10", ItemTaxType: "1", ItemAmount: "0x10" }]
    }));
    assert.ok(r.warnings.some((w) => /SalesAmount 不是有效的數字/.test(w)), r.warnings.join(" "));
    assert.ok(r.warnings.some((w) => /ItemCount 不是有效的數字/.test(w)), r.warnings.join(" "));
    assert.ok(r.warnings.some((w) => /ItemPrice 不是有效的數字/.test(w)), r.warnings.join(" "));
    assert.ok(r.warnings.some((w) => /ItemAmount 不是有效的數字/.test(w)), r.warnings.join(" "));
    assert.strictEqual(r.data.SalesAmount, "0x10");
    assert.strictEqual(r.data.Items[0].ItemCount, "0x10");
    assert.strictEqual(r.data.Items[0].ItemPrice, "0x10");
    assert.strictEqual(r.data.Items[0].ItemAmount, "0x10");
    assert.notStrictEqual(r.data.SalesAmount, 16);
  });

  await t("AllowanceAmount 0x10 warns and stays a string", async () => {
    const r = C.buildEinvoicePayload({
      kind: "allowance", merchantId: "2000132", InvoiceNo: "AB12345678", InvoiceDate: "2026-12-24",
      AllowanceNotify: "E", AllowanceAmount: "0x10",
      items: [{ ItemSeq: 1, ItemName: "商品", ItemCount: 1, ItemWord: "式", ItemPrice: 10, ItemAmount: 10 }]
    });
    assert.ok(r.warnings.some((w) => /AllowanceAmount 不是有效的數字/.test(w)), r.warnings.join(" "));
    assert.strictEqual(r.data.AllowanceAmount, "0x10");
  });

  await t("ItemSeq 0x10 warns and stays a string", async () => {
    const r = C.buildEinvoicePayload(Object.assign({}, ISSUE_CARRIER, {
      items: [{ ItemSeq: "0x10", ItemName: "商品", ItemCount: 1, ItemWord: "式", ItemPrice: 100, ItemTaxType: "1", ItemAmount: 100 }]
    }));
    assert.ok(r.warnings.some((w) => /ItemSeq 不是有效的數字/.test(w)), r.warnings.join(" "));
    assert.strictEqual(r.data.Items[0].ItemSeq, "0x10");
    assert.notStrictEqual(r.data.Items[0].ItemSeq, 16);
    const allow = C.buildEinvoicePayload({
      kind: "allowance", merchantId: "2000132", InvoiceNo: "AB12345678", InvoiceDate: "2026-12-24",
      AllowanceNotify: "E", AllowanceAmount: "10",
      items: [{ ItemSeq: "0x10", ItemName: "商品", ItemCount: 1, ItemWord: "式", ItemPrice: 10, ItemAmount: 10 }]
    });
    assert.ok(allow.warnings.some((w) => /ItemSeq 不是有效的數字/.test(w)), allow.warnings.join(" "));
    assert.strictEqual(allow.data.Items[0].ItemSeq, "0x10");
  });

  await t("ItemSeq blank whitespace warns and is not coerced to 0", async () => {
    const r = C.buildEinvoicePayload(Object.assign({}, ISSUE_CARRIER, {
      items: [{ ItemSeq: "   ", ItemName: "商品", ItemCount: 1, ItemWord: "式", ItemPrice: 100, ItemTaxType: "1", ItemAmount: 100 }]
    }));
    assert.ok(r.warnings.some((w) => /ItemSeq 不是有效的數字/.test(w)), r.warnings.join(" "));
    assert.strictEqual(r.data.Items[0].ItemSeq, "   ");
    assert.notStrictEqual(r.data.Items[0].ItemSeq, 0);
    const allow = C.buildEinvoicePayload({
      kind: "allowance", merchantId: "2000132", InvoiceNo: "AB12345678", InvoiceDate: "2026-12-24",
      AllowanceNotify: "E", AllowanceAmount: "10",
      items: [{ ItemSeq: "   ", ItemName: "商品", ItemCount: 1, ItemWord: "式", ItemPrice: 10, ItemAmount: 10 }]
    });
    assert.ok(allow.warnings.some((w) => /ItemSeq 不是有效的數字/.test(w)), allow.warnings.join(" "));
    assert.strictEqual(allow.data.Items[0].ItemSeq, "   ");
  });

  await t("empty ItemSeq still defaults to i+1", async () => {
    const r = C.buildEinvoicePayload(Object.assign({}, ISSUE_CARRIER, {
      items: [
        { ItemSeq: "", ItemName: "商品A", ItemCount: 1, ItemWord: "式", ItemPrice: 50, ItemTaxType: "1", ItemAmount: 50 },
        { ItemSeq: null, ItemName: "商品B", ItemCount: 1, ItemWord: "式", ItemPrice: 50, ItemTaxType: "1", ItemAmount: 50 }
      ],
      SalesAmount: "100"
    }));
    assert.strictEqual(r.data.Items[0].ItemSeq, 1);
    assert.strictEqual(r.data.Items[1].ItemSeq, 2);
    assert.ok(!r.warnings.some((w) => /ItemSeq 不是有效的數字/.test(w)), r.warnings.join(" "));
  });

  await t("overlong decimal does not become null and warns", async () => {
    const huge = "9".repeat(309);
    const r = C.buildEinvoicePayload(Object.assign({}, ISSUE_CARRIER, {
      SalesAmount: huge,
      items: [{ ItemSeq: 1, ItemName: "商品", ItemCount: huge, ItemWord: "式", ItemPrice: huge, ItemTaxType: "1", ItemAmount: huge }]
    }));
    assert.ok(r.warnings.some((w) => /SalesAmount 不是有效的數字/.test(w)), r.warnings.join(" "));
    assert.ok(r.warnings.some((w) => /ItemCount 不是有效的數字/.test(w)), r.warnings.join(" "));
    assert.ok(r.warnings.some((w) => /ItemPrice 不是有效的數字/.test(w)), r.warnings.join(" "));
    assert.ok(r.warnings.some((w) => /ItemAmount 不是有效的數字/.test(w)), r.warnings.join(" "));
    assert.strictEqual(r.data.SalesAmount, huge);
    assert.strictEqual(r.data.Items[0].ItemAmount, huge);
    assert.ok(r.json.indexOf(": null") < 0, r.json);
    assert.ok(r.json.indexOf(huge) >= 0, r.json);
    assert.ok(!r.warnings.some((w) => /加總 Infinity/.test(w)), r.warnings.join(" "));
    const allow = C.buildEinvoicePayload({
      kind: "allowance", merchantId: "2000132", InvoiceNo: "AB12345678", InvoiceDate: "2026-12-24",
      AllowanceNotify: "E", AllowanceAmount: huge,
      items: [{ ItemSeq: 1, ItemName: "商品", ItemCount: 1, ItemWord: "式", ItemPrice: 10, ItemAmount: huge }]
    });
    assert.ok(allow.warnings.some((w) => /AllowanceAmount 不是有效的數字/.test(w)), allow.warnings.join(" "));
    assert.ok(allow.warnings.some((w) => /ItemAmount 不是有效的數字/.test(w)), allow.warnings.join(" "));
    assert.strictEqual(allow.data.AllowanceAmount, huge);
    assert.ok(allow.json.indexOf(": null") < 0, allow.json);
    assert.ok(!allow.warnings.some((w) => /加總 Infinity/.test(w)), allow.warnings.join(" "));
  });


  await t("blank ItemSeq skips manually filled ItemSeq values (issue)", async () => {
    const r = C.buildEinvoicePayload(Object.assign({}, ISSUE_CARRIER, {
      items: [
        { ItemSeq: 2, ItemName: "商品B", ItemCount: 1, ItemWord: "式", ItemPrice: 50, ItemTaxType: "1", ItemAmount: 50 },
        { ItemSeq: "", ItemName: "商品C", ItemCount: 1, ItemWord: "式", ItemPrice: 50, ItemTaxType: "1", ItemAmount: 50 }
      ],
      SalesAmount: "100"
    }));
    assert.deepStrictEqual(r.data.Items.map((x) => x.ItemSeq), [2, 1]);
    assert.ok(!r.warnings.some((w) => /ItemSeq 重複/.test(w)), r.warnings.join(" "));
  });

  await t("blank ItemSeq skips manual values and fills gaps (issue)", async () => {
    const r = C.buildEinvoicePayload(Object.assign({}, ISSUE_CARRIER, {
      items: [
        { ItemSeq: "", ItemName: "A", ItemCount: 1, ItemWord: "式", ItemPrice: 10, ItemTaxType: "1", ItemAmount: 10 },
        { ItemSeq: "1", ItemName: "B", ItemCount: 1, ItemWord: "式", ItemPrice: 10, ItemTaxType: "1", ItemAmount: 10 },
        { ItemSeq: null, ItemName: "C", ItemCount: 1, ItemWord: "式", ItemPrice: 10, ItemTaxType: "1", ItemAmount: 10 },
        { ItemSeq: 3, ItemName: "D", ItemCount: 1, ItemWord: "式", ItemPrice: 10, ItemTaxType: "1", ItemAmount: 10 },
        { ItemSeq: "", ItemName: "E", ItemCount: 1, ItemWord: "式", ItemPrice: 10, ItemTaxType: "1", ItemAmount: 10 }
      ],
      SalesAmount: "50"
    }));
    const seqs = r.data.Items.map((x) => x.ItemSeq);
    assert.deepStrictEqual(seqs, [2, 1, 4, 3, 5]);
    assert.strictEqual(new Set(seqs).size, seqs.length);
  });

  await t("duplicate manual ItemSeq warns (issue and allowance)", async () => {
    const r = C.buildEinvoicePayload(Object.assign({}, ISSUE_CARRIER, {
      items: [
        { ItemSeq: 1, ItemName: "A", ItemCount: 1, ItemWord: "式", ItemPrice: 50, ItemTaxType: "1", ItemAmount: 50 },
        { ItemSeq: "1", ItemName: "B", ItemCount: 1, ItemWord: "式", ItemPrice: 50, ItemTaxType: "1", ItemAmount: 50 }
      ],
      SalesAmount: "100"
    }));
    assert.ok(r.warnings.some((w) => /ItemSeq 重複：1/.test(w)), r.warnings.join(" "));
    const a = C.buildEinvoicePayload({
      kind: "allowance", merchantId: "2000132", InvoiceNo: "AB12345678", InvoiceDate: "2026-12-24",
      AllowanceNotify: "N", AllowanceAmount: 20,
      items: [
        { ItemSeq: 2, ItemName: "A", ItemCount: 1, ItemWord: "式", ItemPrice: 10, ItemTaxType: "1", ItemAmount: 10 },
        { ItemSeq: "", ItemName: "B", ItemCount: 1, ItemWord: "式", ItemPrice: 10, ItemTaxType: "1", ItemAmount: 10 }
      ]
    });
    assert.deepStrictEqual(a.data.Items.map((x) => x.ItemSeq), [2, 1]);
    const d = C.buildEinvoicePayload({
      kind: "allowance", merchantId: "2000132", InvoiceNo: "AB12345678", InvoiceDate: "2026-12-24",
      AllowanceNotify: "N", AllowanceAmount: 20,
      items: [
        { ItemSeq: 5, ItemName: "A", ItemCount: 1, ItemWord: "式", ItemPrice: 10, ItemTaxType: "1", ItemAmount: 10 },
        { ItemSeq: 5, ItemName: "B", ItemCount: 1, ItemWord: "式", ItemPrice: 10, ItemTaxType: "1", ItemAmount: 10 }
      ]
    });
    assert.ok(d.warnings.some((w) => /ItemSeq 重複：5/.test(w)), d.warnings.join(" "));
  });


  await t("CMV parameter tab switch resets output and invalidates running calculation", async () => {
    const src = require("fs").readFileSync(path.join(__dirname, "..", "static", "tool-ui.js"), "utf8");
    const cmv = src.slice(src.indexOf("function initCmv("));
    assert.ok(/setupFmtTabs\(root, function \(\) \{ resetOutput\(tool\); \}\)/.test(cmv), "initCmv must pass a reset callback to setupFmtTabs");
    const reset = src.slice(src.indexOf("function resetOutput("));
    assert.ok(/tool\.invalidateRun\(\)/.test(reset.slice(0, 800)), "resetOutput must invalidate the running calculation");
  });
  console.log(failed ? "\n" + failed + " FAILED" : "\nALL PASS");
  process.exit(failed ? 1 : 0);
})();
