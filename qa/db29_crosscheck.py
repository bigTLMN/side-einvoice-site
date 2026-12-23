#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DB-29 獨立交叉驗證：以 Python（cryptography + hashlib）重算藍新 MPG TradeInfo／TradeSha，
並以獨立實作驗證統一編號檢查碼，再與 static/tool-core.js（Node Web Crypto）逐位元組比對。
藍新 MPG_1.1.1 填充為 32-byte PKCS#7 風格（與 qa/p5b_crosscheck.py 相同）。
用法：python3 qa/db29_crosscheck.py
"""
import hashlib
import json
import os
import subprocess
import sys

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILED = 0


def ok(name, cond, detail=""):
    global FAILED
    print(("PASS " if cond else "FAIL ") + name + ((" " + detail) if detail else ""))
    if not cond:
        FAILED += 1


def php_urlencode(s):
    out = []
    for b in s.encode("utf-8"):
        if (48 <= b <= 57) or (65 <= b <= 90) or (97 <= b <= 122) or b in (45, 95, 46):
            out.append(chr(b))
        elif b == 32:
            out.append("+")
        else:
            out.append("%" + "%02X" % b)
    return "".join(out)


def pad32(data):
    pad = 32 - (len(data) % 32)
    return data + bytes([pad] * pad)


def encrypt(query, key, iv):
    e = Cipher(algorithms.AES(key.encode()), modes.CBC(iv.encode())).encryptor()
    return (e.update(pad32(query.encode("utf-8"))) + e.finalize()).hex()


def decrypt(hex_ct, key, iv):
    d = Cipher(algorithms.AES(key.encode()), modes.CBC(iv.encode())).decryptor()
    p = d.update(bytes.fromhex(hex_ct)) + d.finalize()
    pad = p[-1]
    if pad < 1 or pad > 32 or p[-pad:] != bytes([pad] * pad):
        raise ValueError("bad padding")
    return p[:-pad].decode("utf-8")


def trade_sha(ti, key, iv):
    return hashlib.sha256(("HashKey=%s&%s&HashIV=%s" % (key, ti, iv)).encode("utf-8")).hexdigest().upper()


def ref_taxid(v):
    if len(v) != 8 or not v.isdigit() or not v.isascii():
        return False
    w = [1, 2, 1, 2, 1, 2, 4, 1]
    s = sum((int(d) * k) // 10 + (int(d) * k) % 10 for d, k in zip(v, w))
    return s % 5 == 0 or (v[6] == "7" and (s + 1) % 5 == 0)


KEY = "Fs5cX1TGqYM2PpdbE14a9H83YQSQF5jn"
IV = "C6AcmfqJILwgnhIP"
DOC_QUERY = ("MerchantID=MS127874575&RespondType=String&TimeStamp=1695795410&Version=2.0"
             "&MerchantOrderNo=Vanespl_ec_1695795410&Amt=30&ItemDesc=test"
             "&NotifyURL=https%3A%2F%2Fwebhook.site%2Fd4db5ad1-2278-466a-9d66-78585c0dbadb")
DOC_TI = ("f79eac33c4f3245d58f17b544c5d38b09457a6d77e77bae6f10fcc7236fe153ccef1a80001c0746afc063a7570"
          "f80ad970d8a32c72332c9ec5547410188007876bdca2bafa52d07d31b6b183f2204d6e4feee6d245e286ab198c"
          "f95422ad5843c7696fc943cbb65979ad207607d4b5d97dac4a90ccd5e7a37adb7d7062e838be09d94e8c5dfa145"
          "c048e17feabe58c2e310792f0f50f5af32961ffb07ff6649ae1021ad558242551de5f09316e3182e198775e5d1"
          "ad5b66a70be290004de750fa85d86b0c2f087b40005d89e048be2ab6fd83f1c522494c093426a10a1f73fe4")
DOC_SHA = "84E4D9F96537E029F8450BE1E759080F9AF6995921B7F6F9AAFDDD2C36E7B287"

cases = []
for n in range(70):
    cases.append([["MerchantID", "MS127874575"], ["ItemDesc", "商品 測試~!*()" + "z" * n], ["Amt", "30"]])
cases.append([["MerchantID", "MS127874575"], ["RespondType", "String"], ["TimeStamp", "1695795410"], ["Version", "2.0"],
              ["MerchantOrderNo", "Vanespl_ec_1695795410"], ["Amt", "30"], ["ItemDesc", "test"],
              ["NotifyURL", "https://webhook.site/d4db5ad1-2278-466a-9d66-78585c0dbadb"]])

js = r'''
const C = require(process.argv[1]);
let input = "";
process.stdin.on("data", d => input += d);
process.stdin.on("end", async () => {
  const payload = JSON.parse(input);
  const cases = payload.cases;
  const out = [];
  for (const c of cases) {
    const ps = c.params.map(([key, value]) => ({ key, value }));
    const r = await C.newebMpgEncrypt(ps, c.key, c.iv);
    const d = await C.newebMpgDecryptVerify(r.tradeInfo, c.key, c.iv, r.tradeSha);
    out.push({ query: r.query, tradeInfo: r.tradeInfo, tradeSha: r.tradeSha, dec: d.decrypt.text, shaStatus: d.shaStatus });
  }
  const tax = {};
  for (const v of payload.taxids) { const r = C.twIdValidate(v, "taxid"); tax[v] = r.valid; }
  console.log(JSON.stringify({ out, tax }));
});
'''
taxids = ["04595257", "04595252", "12345675", "12345670", "10458575", "10458574", "10458570", "12345678", "04595250"]
for a in range(10):
    for b in range(10):
        for pre in ("045952", "123456", "532125", "220991", "987654"):
            taxids.append(pre + str(a) + str(b))

payload = {"cases": [{"params": c, "key": KEY, "iv": IV} for c in cases], "taxids": taxids}
proc = subprocess.run(["node", "-e", js, os.path.join(ROOT, "static", "tool-core.js")],
                      input=json.dumps(payload), capture_output=True, text=True)
if proc.returncode != 0:
    print(proc.stderr)
    sys.exit(1)
res = json.loads(proc.stdout)

ok("python official manual TradeInfo", encrypt(DOC_QUERY, KEY, IV) == DOC_TI)
ok("python official manual TradeSha", trade_sha(DOC_TI, KEY, IV) == DOC_SHA)
ok("python official manual decrypt", decrypt(DOC_TI, KEY, IV) == DOC_QUERY)

mismatch = 0
for c, o in zip(cases, res["out"]):
    q = "&".join(php_urlencode(k) + "=" + php_urlencode(v) for k, v in c)
    ti = encrypt(q, KEY, IV)
    sha = trade_sha(ti, KEY, IV)
    if not (o["query"] == q and o["tradeInfo"] == ti and o["tradeSha"] == sha and o["dec"] == q and o["shaStatus"] == "match"):
        mismatch += 1
        print("  mismatch for", q, o)
    if decrypt(o["tradeInfo"], KEY, IV) != q:
        mismatch += 1
ok("python vs JS TradeInfo/TradeSha bit-for-bit, %d cases" % len(cases), mismatch == 0)

bad = [v for v in taxids if res["tax"][v] != ref_taxid(v)]
ok("python vs JS taxid check, %d cases" % len(taxids), not bad, ("diff: " + ",".join(bad)) if bad else "")

print("db29_crosscheck:", "ALL PASS" if FAILED == 0 else "%d FAILED" % FAILED)
sys.exit(1 if FAILED else 0)
