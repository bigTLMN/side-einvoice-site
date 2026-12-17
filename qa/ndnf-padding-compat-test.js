/**
 * Phase 5C Final：藍新 NDNF-1.2.6 官方向量與 16-byte／32-byte 填充差異核對。
 * 來源：artifacts/tmp/mpg.txt（NDNF-1.2.6 §4.1）。不得自行補造缺少內容。
 * 不改寫密碼學核心；只驗證相容性事實。
 *
 * 用法：node qa/ndnf-padding-compat-test.js
 */
"use strict";
const assert = require("assert");
const path = require("path");
const crypto = require("crypto");
const C = require(path.join(__dirname, "..", "static", "tool-core.js"));

const NP_KEY = "Fs5cX1TGqYM2PpdbE14a9H83YQSQF5jn";
const NP_IV = "C6AcmfqJILwgnhIP";

// mpg.txt §4.1.1「執行完成後」明文
const NDNF_PLAIN =
  "MerchantID=MS127874575&RespondType=String&TimeStamp=1695795410&Version=" +
  "2.0&MerchantOrderNo=Vanespl_ec_1695795410&Amt=30&ItemDesc=test&NotifyUR" +
  "L=https%3A%2F%2Fwebhook.site%2Fd4db5ad1-2278-466a-9d66-78585c0dbadb";

const NDNF_ENC_HEX = (
  "f79eac33c4f3245d58f17b544c5d38b09457a6d77e77bae6f10fcc7236fe153ccef1a80" +
  "001c0746afc063a7570f80ad970d8a32c72332c9ec5547410188007876bdca2bafa52d0" +
  "7d31b6b183f2204d6e4feee6d245e286ab198cf95422ad5843c7696fc943cbb65979ad2" +
  "07607d4b5d97dac4a90ccd5e7a37adb7d7062e838be09d94e8c5dfa145c048e17feabe5" +
  "8c2e310792f0f50f5af32961ffb07ff6649ae1021ad558242551de5f09316e3182e1987" +
  "75e5d1ad5b66a70be290004de750fa85d86b0c2f087b40005d89e048be2ab6fd83f1c52" +
  "2494c093426a10a1f73fe4"
).replace(/\s+/g, "");

const NDNF_DEC_HEX = (
  "ee11d1501e6dc8433c75988258f2343d11f4d0a423be672e8e02aaf373c53c2" +
  "363aeffdb4992579693277359b3e449ebe644d2075fdfbc10150b1c40e7d24cb215febe" +
  "fdb85b16a5cde449f6b06c58a5510d31e8d34c95284d459ae4b52afc1509c2800976a5c" +
  "0b99ef24cfd28a2dfc8004215a0c98a1d3c77707773c2f2132f9a9a4ce3475cb888c2ad" +
  "372485971876f8e2fec0589927544c3463d30c785c2d3bd947c06c8c33cf43e131f5793" +
  "9e1f7e3b3d8c3f08a84f34ef1a67a08efe177f1e663ecc6bedc7f82640a1ced807b5486" +
  "33cfa72d060864271ec79854ee2f5a170aa902000e7c61d1269165de330fce7d10663d1" +
  "668c711571776365bfdcd7ddc915dcb90d31a9f27af9b79a443ca8302e508b0dbaac817" +
  "d44cfc44247ae613075dde4ac960f1bdff4173b915e4344bc4567bd32e86be7d796e6d9" +
  "b9cf20476e4996e98ccc315f1ed03a34139f936797d971f2a3f90bc18f8a155a290bcbc" +
  "f04f4277171c305bf554f5cba243154b30082748a81f2e5aa432ef9950cc9668cd4330e" +
  "f7c37537a6dcb5e6ef01b4eca9705e4b097cf6913ee96e81d0389e5f775"
).replace(/\s+/g, "");

// mpg.txt §4.1.4 解密結果（完整明文，逐字比對）
const NDNF_DEC_PLAIN =
  "Status=SUCCESS&Message=%E6%8E%88%E6%AC%8A%E6%88%90%E5%8A%9F&MerchantID=" +
  "MS127874575&Amt=30&TradeNo=23092714215835071&MerchantOrderNo=Vanespl_ec" +
  "_1695795668&RespondType=String&IP=123.51.237.115&EscrowBank=HNCB&Paymen" +
  "tType=CREDIT&RespondCode=00&Auth=115468&Card6No=400022&Card4No=1111&Exp" +
  "=2609&AuthBank=KGI&TokenUseStatus=0&InstFirst=0&InstEach=0&Inst=0&ECI=&" +
  "PayTime=2023-09-27+14%3A21%3A59&PaymentMethod=CREDIT";

/** 官方加密範例對應的參數（NotifyURL 傳未編碼值，由工具 buildPhpQuery 編碼）。 */
const NDNF_ENCRYPT_PARAMS = [
  { key: "MerchantID", value: "MS127874575" },
  { key: "RespondType", value: "String" },
  { key: "TimeStamp", value: "1695795410" },
  { key: "Version", value: "2.0" },
  { key: "MerchantOrderNo", value: "Vanespl_ec_1695795410" },
  { key: "Amt", value: "30" },
  { key: "ItemDesc", value: "test" },
  { key: "NotifyURL", value: "https://webhook.site/d4db5ad1-2278-466a-9d66-78585c0dbadb" },
];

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

function opensslPkcs7EncryptHex(plain, key, iv) {
  const cipher = crypto.createCipheriv("aes-256-cbc", Buffer.from(key, "utf8"), Buffer.from(iv, "utf8"));
  cipher.setAutoPadding(true);
  const enc = Buffer.concat([cipher.update(Buffer.from(plain, "utf8")), cipher.final()]);
  return enc.toString("hex");
}

function padLen(n, block) {
  return block - (n % block);
}

(async () => {
  assert.ok(C.hasWebCrypto(), "Web Crypto required");

  await t("NDNF plaintext byte length recorded", async () => {
    const n = Buffer.byteLength(NDNF_PLAIN, "utf8");
    console.log("INFO NDNF_PLAIN_BYTES", n, "pad16", padLen(n, 16), "pad32", padLen(n, 32));
    assert.ok(n > 100);
  });

  await t("NDNF encrypt vector f79eac33… matches openssl 16-byte PKCS7", async () => {
    const opensslHex = opensslPkcs7EncryptHex(NDNF_PLAIN, NP_KEY, NP_IV);
    assert.strictEqual(opensslHex, NDNF_ENC_HEX, "official encrypt vector must match openssl 16-byte PKCS7");
  });

  await t("NDNF encrypt via C.tradeInfoEncrypt: query matches official plaintext", async () => {
    const r = await C.tradeInfoEncrypt(NDNF_ENCRYPT_PARAMS, NP_KEY, NP_IV);
    assert.strictEqual(r.ok, true, (r.errors || []).join("; "));
    assert.strictEqual(r.query, NDNF_PLAIN, "tool query must equal official NDNF plaintext byte-for-byte");
    console.log("INFO tradeInfoEncrypt queryBytes", r.queryBytes, "paddedBytes", r.paddedBytes, "cipherBytes", r.cipherBytes);
  });

  await t("NDNF encrypt via C.tradeInfoEncrypt vs official 16-byte ciphertext (honest)", async () => {
    const r = await C.tradeInfoEncrypt(NDNF_ENCRYPT_PARAMS, NP_KEY, NP_IV);
    assert.strictEqual(r.ok, true, (r.errors || []).join("; "));
    const toolHex = String(r.tradeInfo || "").toLowerCase();
    const n = Buffer.byteLength(NDNF_PLAIN, "utf8");
    const samePadBoundary = padLen(n, 32) === padLen(n, 16);
    console.log("INFO same_pad_boundary", samePadBoundary, "tool_eq_official", toolHex === NDNF_ENC_HEX);
    console.log("INFO LIMIT tool uses 32-byte PKCS7 via C.tradeInfoEncrypt; official NDNF vector is 16-byte PKCS7");
    if (samePadBoundary) {
      assert.strictEqual(toolHex, NDNF_ENC_HEX, "when pad boundaries coincide, C.tradeInfoEncrypt should match official encrypt");
    } else {
      assert.notStrictEqual(
        toolHex,
        NDNF_ENC_HEX,
        "when pad boundaries differ, must not claim C.tradeInfoEncrypt identical to NDNF 16-byte encrypt vector"
      );
    }
  });

  await t("NDNF decrypt example ee11d150… via C.tradeInfoDecrypt full plaintext", async () => {
    const r = await C.tradeInfoDecrypt(NDNF_DEC_HEX, NP_KEY, NP_IV);
    assert.strictEqual(r.ok, true, (r.errors || []).join("; "));
    const text = String(r.text || (r.steps && r.steps.raw) || "");
    assert.strictEqual(
      text,
      NDNF_DEC_PLAIN,
      "decrypt plaintext must match official example byte-for-byte; got_len=" +
        Buffer.byteLength(text, "utf8") +
        " expect_len=" +
        Buffer.byteLength(NDNF_DEC_PLAIN, "utf8")
    );
    console.log("INFO decrypt_ok bytes", Buffer.byteLength(text, "utf8"));
  });

  await t("padding lengths that distinguish 16-byte vs 32-byte blocks via C.tradeInfoEncrypt", async () => {
    const lengths = [10, 20, 42, 48];
    const diffs = [];
    const sames = [];
    for (const n of lengths) {
      // 用單一參數值湊出指定 UTF-8 位元組長度的 query：k= + value
      // query = "k=" + value → 2 + value.length = n  ⇒ value.length = n - 2
      assert.ok(n >= 2, "n too small");
      const value = "x".repeat(n - 2);
      const r = await C.tradeInfoEncrypt([{ key: "k", value }], NP_KEY, NP_IV);
      assert.strictEqual(r.ok, true, (r.errors || []).join("; "));
      assert.strictEqual(r.queryBytes, n, "queryBytes");
      const toolHex = String(r.tradeInfo || "").toLowerCase();
      const opensslHex = opensslPkcs7EncryptHex(r.query, NP_KEY, NP_IV);
      const row = { n, pad16: padLen(n, 16), pad32: padLen(n, 32), same: toolHex === opensslHex };
      if (row.same) sames.push(row); else diffs.push(row);
      console.log("INFO pad-compare", JSON.stringify(row));
    }
    assert.ok(diffs.length >= 1, "need at least one length where 16-byte and 32-byte ciphertexts differ");
    assert.ok(sames.length >= 1, "need at least one length where they coincide");
  });

  console.log("TOTAL FAIL", failed);
  process.exit(failed ? 1 : 0);
})().catch((e) => {
  console.error(e);
  process.exit(2);
});
