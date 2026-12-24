#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DB-30 獨立交叉驗證：
- 以 Python cryptography 依綠界電子發票 Data 規格（PHP urlencode 規則 URL Encode → AES-128-CBC PKCS7 → Base64）
  重算加密結果，並解密 JS 產生的 Data，與 static/tool-core.js（Node Web Crypto）逐位元組比對。
- 以 Python Decimal（ROUND_HALF_UP）獨立計算 5% 營業稅，與 JS 試算結果比對。
用法：python qa/db30_crosscheck.py   （Windows 上 python3 不可用時改用 python）
"""
import base64
import json
import os
import shutil
import subprocess
import sys
from decimal import Decimal, ROUND_HALF_UP

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILED = 0
KEY = "ejCk326UnaZWKisg"
IV = "q9jcZX8Ib9LM8wYk"


def ok(name, cond, detail=""):
    global FAILED
    print(("PASS " if cond else "FAIL ") + name + ((" " + detail) if detail else ""))
    if not cond:
        FAILED += 1


def php_urlencode(s, upper=True):
    out = []
    for b in s.encode("utf-8"):
        if (48 <= b <= 57) or (65 <= b <= 90) or (97 <= b <= 122) or b in (45, 95, 46):
            out.append(chr(b))
        elif b == 32:
            out.append("+")
        else:
            h = "%02X" % b
            out.append("%" + (h if upper else h.lower()))
    return "".join(out)


def php_urldecode(s):
    raw = bytearray()
    i = 0
    while i < len(s):
        c = s[i]
        if c == "%":
            raw.append(int(s[i + 1:i + 3], 16))
            i += 3
        elif c == "+":
            raw.append(32)
            i += 1
        else:
            raw.extend(c.encode("utf-8"))
            i += 1
    return bytes(raw).decode("utf-8")


def encrypt(plain, key, iv, upper=True):
    data = php_urlencode(plain, upper).encode("utf-8")
    pad = 16 - (len(data) % 16)
    data += bytes([pad] * pad)
    e = Cipher(algorithms.AES(key.encode()), modes.CBC(iv.encode())).encryptor()
    return base64.b64encode(e.update(data) + e.finalize()).decode()


def decrypt(b64, key, iv):
    d = Cipher(algorithms.AES(key.encode()), modes.CBC(iv.encode())).decryptor()
    p = d.update(base64.b64decode(b64)) + d.finalize()
    pad = p[-1]
    if pad < 1 or pad > 16 or p[-pad:] != bytes([pad] * pad):
        raise ValueError("bad padding")
    return php_urldecode(p[:-pad].decode("utf-8"))


vectors = [
    '{"Name":"Test","ID":"A123456789"}',
    '{"ItemName":"台灣高山茶（禮盒）","CustomerName":"測試買受人"}',
    '{"ItemName":"手工餅乾 A+B! *特價* (50%) ~組合~ \'經典\'&限定/款"}',
    '{"s":"!()*\'-_.~+%&/"}',
    '{"sp":"a b  c","pct":"100%","eq":"a=b&c"}',
    '{"n":[1,2,3],"b":true,"z":null,"f":12.50}',
    '{}',
    '[]',
]
for n in [15, 16, 17, 31, 32]:
    vectors.append('"' + "x" * (n - 2) + '"')
    vectors.append('{"k":"' + "台" * 0 + "y" * max(0, n - 8) + '"}')
for k in range(0, 40):
    vectors.append('{"ItemName":"商品' + "z" * k + '","ItemCount":1}')

js = r'''
const C = require(process.argv[1]);
let input = "";
process.stdin.on("data", d => input += d);
process.stdin.on("end", async () => {
  const p = JSON.parse(input);
  const out = [];
  for (const v of p.vectors) {
    for (const up of [true, false]) {
      const e = await C.ecInvEncrypt(v.plain, v.key, v.iv, up);
      const d = e.ok ? await C.ecInvDecrypt(e.data, v.key, v.iv) : null;
      out.push({ upper: up, ok: e.ok, encoded: e.encoded, data: e.data, dec: d && d.ok ? d.text : null });
    }
  }
  const pdec = [];
  for (const d of p.pythonData) {
    const r = await C.ecInvDecrypt(d.data, d.key, d.iv);
    pdec.push(r.ok ? r.text : null);
  }
  const vat = { single: [], orders: [] };
  for (const n of p.amounts) {
    const a = C.vatSingle(String(n), "untaxed"), b = C.vatSingle(String(n), "taxed");
    vat.single.push([n, a.tax, a.taxed, b.untaxed, b.tax]);
  }
  for (const o of p.orders) {
    const r = C.vatOrder(o.rows, o.opts);
    vat.orders.push(r.ok ? { sum: r.sum, back: r.back, byUntaxed: r.byUntaxed, hasDiff: r.hasDiff,
      shares: r.items.map(i => i.discountShare), nets: r.items.map(i => [i.untaxed, i.tax, i.taxed]) } : null);
  }
  console.log(JSON.stringify({ out, pdec, vat }));
});
'''

payload_vectors = [{"plain": v, "key": KEY, "iv": IV} for v in vectors]
python_data = [{"data": encrypt(v, KEY, IV, True), "key": KEY, "iv": IV, "plain": v} for v in vectors]
amounts = list(range(0, 5001)) + [9999, 12345, 99999, 1000000]
orders = []
import random
random.seed(30)
for i in range(60):
    rows = [{"name": "品項%d" % j, "qty": str(random.choice([1, 2, 3])), "price": str(random.randint(1, 400))} for j in range(random.randint(1, 6))]
    orders.append({"rows": rows, "opts": {"discount": str(random.randint(0, 3)), "remainderTo": random.choice(["last", "largest"])}})

node = shutil.which("node")
proc = subprocess.run([node, "-e", js, os.path.join(ROOT, "static", "tool-core.js")],
                      input=json.dumps({"vectors": payload_vectors, "pythonData": python_data, "amounts": amounts, "orders": orders}),
                      capture_output=True, text=True, encoding="utf-8")
if proc.returncode != 0:
    print(proc.stderr)
    sys.exit(1)
res = json.loads(proc.stdout)

ok("official vector upper", encrypt('{"Name":"Test","ID":"A123456789"}', KEY, IV, True) ==
   "uvI4yrErM37XNQkXGAgRgJAgHn2t72jahaMZzYhWL1HmvH4WV18VJDP2i9pTbC+tby5nxVExLLFyAkbjbS2Dvg==")
ok("official vector lower", encrypt('{"Name":"Test","ID":"A123456789"}', KEY, IV, False) ==
   "ZD/z07UvdmL3aYz0tsVo+bFXF5VldNcns6ezyfea777KOmLiizrUNDYe+v1bh2QTT4AySf1NICgXxWXB6f7c6A==")

mismatch = 0
idx = 0
for v in vectors:
    for up in (True, False):
        o = res["out"][idx]
        idx += 1
        exp_enc = php_urlencode(v, up)
        exp_data = encrypt(v, KEY, IV, up)
        if not (o["ok"] and o["encoded"] == exp_enc and o["data"] == exp_data and o["dec"] == v):
            mismatch += 1
            print("  mismatch", repr(v), up, o)
ok("python cryptography vs JS encrypt/decrypt bit-for-bit, %d vectors x 2 cases" % len(vectors), mismatch == 0)

bad = [d["plain"] for d, got in zip(python_data, res["pdec"]) if got != d["plain"]]
ok("JS decrypts Python-generated Data, %d cases" % len(python_data), not bad, repr(bad[:3]) if bad else "")

lens = set(len(v.encode("utf-8")) for v in vectors)
ok("boundary JSON lengths 15/16/17/31/32 included", {15, 16, 17, 31, 32} <= lens)


def hu(x):
    return int(x.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


vbad = 0
for n, tax, taxed, b_un, b_tax in res["vat"]["single"]:
    d = Decimal(n)
    t = hu(d * Decimal("0.05"))
    u = hu(d / Decimal("1.05"))
    if not (tax == t * 100 and taxed == (n + t) * 100 and b_un == u * 100 and b_tax == (n - u) * 100):
        vbad += 1
ok("python Decimal vs JS VAT single conversion, %d amounts x 2 directions" % len(amounts), vbad == 0)

obad = 0
for o, r in zip(orders, res["vat"]["orders"]):
    if r is None:
        obad += 1
        continue
    su = sum(Decimal(i[0]) for i in r["nets"]) / 100
    st = sum(Decimal(i[1]) for i in r["nets"]) / 100
    sg = sum(Decimal(i[2]) for i in r["nets"]) / 100
    back_u = hu(sg / Decimal("1.05"))
    by_g = su + hu(su * Decimal("0.05"))
    diff = (su != back_u) or (st != sg - back_u) or (by_g != sg)
    if bool(r["hasDiff"]) != bool(diff) or sum(r["shares"]) != int(o["opts"]["discount"]) * 100:
        obad += 1
ok("python Decimal vs JS multi-item diff detection and discount totals, %d orders" % len(orders), obad == 0)

print("db30_crosscheck:", "ALL PASS" if FAILED == 0 else "%d FAILED" % FAILED)
sys.exit(1 if FAILED else 0)
