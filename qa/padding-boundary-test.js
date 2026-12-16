/**
 * Phase 5B／5C 補驗：TradeInfo 32-byte 自訂填充 vs Web Crypto 自動 PKCS7 相容性，
 * 以及 UTF-8 明文位元組長度邊界（1/15/16/17/31/32/33/63/64/65）與獨立 Python 實作逐字節比對。
 * 用法：node qa/padding-boundary-test.js
 */
"use strict";
const assert = require("assert");
const path = require("path");
const { spawnSync } = require("child_process");
const C = require(path.join(__dirname, "..", "static", "tool-core.js"));

const KEY = "12345678901234567890123456789012";
const IV = "1234567890123456";
const LENGTHS = [1, 15, 16, 17, 31, 32, 33, 63, 64, 65];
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

async function encryptRawLikeTradeInfo(plain, hashKey, hashIV) {
  const enc = new TextEncoder();
  const padded = C.padPkcs7Custom(enc.encode(plain), 32);
  const key = await crypto.subtle.importKey("raw", enc.encode(hashKey), { name: "AES-CBC" }, false, ["encrypt"]);
  const full = new Uint8Array(await crypto.subtle.encrypt({ name: "AES-CBC", iv: enc.encode(hashIV) }, key, padded));
  assert.ok(full.length >= 16);
  const ct = full.subarray(0, full.length - 16);
  return Buffer.from(ct).toString("hex");
}

function pythonHexForLengths() {
  const py = `
# -*- coding: utf-8 -*-
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
KEY = b"12345678901234567890123456789012"
IV = b"1234567890123456"
LENGTHS = [1, 15, 16, 17, 31, 32, 33, 63, 64, 65]

def pad32(data):
    pad = 32 - (len(data) % 32)
    return data + bytes([pad] * pad)

def enc(plain: bytes) -> str:
    padded = pad32(plain)
    c = Cipher(algorithms.AES(KEY), modes.CBC(IV)).encryptor()
    return (c.update(padded) + c.finalize()).hex()

for n in LENGTHS:
    plain = ("a" * n).encode("utf-8")
    print(n, enc(plain), len(pad32(plain)))
`;
  const r = spawnSync("python", ["-c", py], { encoding: "utf8" });
  if (r.status !== 0) throw new Error("python failed: " + (r.stderr || r.stdout));
  const map = new Map();
  for (const line of r.stdout.trim().split(/\r?\n/)) {
    const [n, hex, paddedLen] = line.trim().split(/\s+/);
    map.set(Number(n), { hex, paddedLen: Number(paddedLen) });
  }
  return map;
}

(async () => {
  assert.ok(C.hasWebCrypto(), "Web Crypto required");

  await t("padPkcs7Custom / stripPkcs7Custom round-trip for boundary lengths", async () => {
    const enc = new TextEncoder();
    for (const n of LENGTHS) {
      const raw = enc.encode("a".repeat(n));
      const padded = C.padPkcs7Custom(raw, 32);
      assert.strictEqual(padded.length % 32, 0, "len=" + n);
      const expectedPad = 32 - (n % 32);
      assert.strictEqual(padded.length, n + expectedPad);
      assert.strictEqual(padded[padded.length - 1], expectedPad);
      const stripped = C.stripPkcs7Custom(padded, 32);
      assert.strictEqual(stripped.length, n);
      assert.deepStrictEqual(Buffer.from(stripped), Buffer.from(raw));
    }
  });

  await t("stripPkcs7Custom rejects invalid padding (0, 33, mismatch)", async () => {
    assert.throws(() => C.stripPkcs7Custom(new Uint8Array(32), 32));
    const badRange = new Uint8Array(32); badRange.fill(33);
    assert.throws(() => C.stripPkcs7Custom(badRange, 32));
    const mismatch = C.padPkcs7Custom(new TextEncoder().encode("abc"), 32);
    mismatch[mismatch.length - 2] = 0xff;
    assert.throws(() => C.stripPkcs7Custom(mismatch, 32));
  });

  const pyMap = pythonHexForLengths();

  await t("JS Web Crypto strip-compat encrypt matches Python pad32+AES byte-for-byte", async () => {
    for (const n of LENGTHS) {
      const plain = "a".repeat(n);
      const jsHex = await encryptRawLikeTradeInfo(plain, KEY, IV);
      const py = pyMap.get(n);
      assert.ok(py, "missing python vector for " + n);
      assert.strictEqual(jsHex, py.hex, "mismatch at length " + n);
      const padded = C.padPkcs7Custom(new TextEncoder().encode(plain), 32);
      assert.strictEqual(padded.length, py.paddedLen);
    }
  });

  await t("tradeInfoDecrypt recovers boundary plaintexts (official 32-byte pad)", async () => {
    for (const n of LENGTHS) {
      const plain = "a".repeat(n);
      const hex = pyMap.get(n).hex;
      const r = await C.tradeInfoDecrypt(hex, KEY, IV);
      assert.strictEqual(r.ok, true, "decrypt fail n=" + n + " " + (r.errors || []).join(";"));
      assert.strictEqual(r.text, plain);
      assert.strictEqual(r.steps.plainBytes, n);
    }
  });

  await t("tradeInfoEncrypt (query params) still matches official MPG vector", async () => {
    const params = [
      ["MerchantID", "3430112"], ["RespondType", "JSON"], ["TimeStamp", "1485232229"],
      ["Version", "1.4"], ["MerchantOrderNo", "S_1485232229"], ["Amt", "40"], ["ItemDesc", "UnitTest"],
    ].map(([k, v]) => ({ key: k, value: v }));
    const expect = "ff91c8aa01379e4de621a44e5f11f72e4d25bdb1a18242db6cef9ef07d80b0165e476fd1d9acaa53170272c82d122961e1a0700a7427cfa1cf90db7f6d6593bbc93102a4d4b9b66d9974c13c31a7ab4bba1d4e0790f0cbbbd7ad64c6d3c8012a601ceaa808bff70f94a8efa5a4f984b9d41304ffd879612177c622f75f4214fa";
    const r = await C.tradeInfoEncrypt(params, KEY, IV);
    assert.strictEqual(r.ok, true);
    assert.strictEqual(r.tradeInfo, expect);
    const d = await C.tradeInfoDecrypt(expect, KEY, IV);
    assert.strictEqual(d.ok, true);
    assert.strictEqual(d.form.find((p) => p.key === "ItemDesc").value, "UnitTest");
  });

  await t("decrypt rejects truncated / non-block / garbage ciphertext", async () => {
    const good = pyMap.get(16).hex;
    const trunc = await C.tradeInfoDecrypt(good.slice(0, good.length - 2), KEY, IV);
    assert.strictEqual(trunc.ok, false);
    const odd = await C.tradeInfoDecrypt("ab", KEY, IV);
    assert.strictEqual(odd.ok, false);
    const garbage = await C.tradeInfoDecrypt("00".repeat(32), KEY, IV);
    assert.strictEqual(garbage.ok, false);
  });

  console.log(failed ? "\n" + failed + " FAILED" : "\nALL PASS");
  process.exit(failed ? 1 : 0);
})();
