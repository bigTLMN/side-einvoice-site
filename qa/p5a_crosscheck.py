# -*- coding: utf-8 -*-
"""Phase 5A 獨立語言交叉驗證（Python hashlib / cryptography）。
只使用綠界公開測試金鑰與官方文件範例。查閱官方頁面日期：2026-03-16。
用法：python qa/p5a_crosscheck.py
"""
from __future__ import annotations

import base64
import hashlib
import json
import sys
import urllib.parse

FAILED = 0


def ok(name: str, cond: bool, detail: str = "") -> None:
    global FAILED
    if cond:
        print("PASS", name, detail)
    else:
        FAILED += 1
        print("FAIL", name, detail)


def ecpay_check_mac(params: dict, hash_key: str, hash_iv: str) -> str:
    items = sorted(
        ((k, v) for k, v in params.items() if k != "CheckMacValue"),
        key=lambda kv: kv[0].lower(),
    )
    raw = "HashKey=" + hash_key + "&" + "&".join(f"{k}={v}" for k, v in items) + "&HashIV=" + hash_iv
    encoded = urllib.parse.quote_plus(raw, safe="-_.!*()").lower()
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest().upper()


def php_urlencode(s: str, upper: bool) -> str:
    """近似 PHP urlencode：空白→+；其餘非 -_. 與英數字→%XX。"""
    out = []
    for b in s.encode("utf-8"):
        if (48 <= b <= 57) or (65 <= b <= 90) or (97 <= b <= 122) or b in (45, 95, 46):
            out.append(chr(b))
        elif b == 32:
            out.append("+")
        else:
            hx = f"{b:02X}" if upper else f"{b:02x}"
            out.append("%" + hx)
    return "".join(out)


def main() -> int:
    # --- CheckMacValue 官方範例 ---
    params = {
        "TradeDesc": "促銷方案",
        "PaymentType": "aio",
        "MerchantTradeDate": "2023/03/12 15:30:23",
        "MerchantTradeNo": "ecpay20230312153023",
        "MerchantID": "3002607",
        "ReturnURL": "https://www.ecpay.com.tw/receive.php",
        "ItemName": "Apple iphone 15",
        "TotalAmount": "30000",
        "ChoosePayment": "ALL",
        "EncryptType": "1",
    }
    key, iv = "pwFHCqoQZGmho4w6", "EkRm7iFT261dpevs"
    expect = "6C51C9E6888DE861FD62FB1DD17029FC742634498FD813DC43D4243B5685B840"
    got = ecpay_check_mac(params, key, iv)
    ok("Python CMV official vector", got == expect, got)

    # --- AES 官方向量（優先 cryptography，否則用 PyCryptodome 風格備援說明）---
    plain = '{"Name":"Test","ID":"A123456789"}'
    akey, aiv = b"ejCk326UnaZWKisg", b"q9jcZX8Ib9LM8wYk"
    upper_ct = "uvI4yrErM37XNQkXGAgRgJAgHn2t72jahaMZzYhWL1HmvH4WV18VJDP2i9pTbC+tby5nxVExLLFyAkbjbS2Dvg=="
    lower_ct = "ZD/z07UvdmL3aYz0tsVo+bFXF5VldNcns6ezyfea777KOmLiizrUNDYe+v1bh2QTT4AySf1NICgXxWXB6f7c6A=="

    try:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        from cryptography.hazmat.primitives.padding import PKCS7
    except ImportError:
        # 標準庫無法直接做 AES-CBC+PKCS7；改用 openssl 子行程作為第二獨立路徑
        import subprocess
        import tempfile
        import os

        def openssl_aes(data: bytes, encrypt: bool, key: bytes, iv: bytes) -> bytes:
            mode = "-e" if encrypt else "-d"
            with tempfile.NamedTemporaryFile(delete=False) as kf, tempfile.NamedTemporaryFile(delete=False) as ivf, tempfile.NamedTemporaryFile(delete=False) as inf:
                kf.write(key); kf.flush()
                ivf.write(iv); ivf.flush()
                inf.write(data); inf.flush()
                kpath, ivpath, inpath = kf.name, ivf.name, inf.name
            outpath = inpath + ".out"
            try:
                cmd = [
                    "openssl", "enc", "-aes-128-cbc", mode, "-K", key.hex(), "-iv", iv.hex(),
                    "-in", inpath, "-out", outpath,
                ]
                subprocess.check_call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                with open(outpath, "rb") as f:
                    return f.read()
            finally:
                for p in (kpath, ivpath, inpath, outpath):
                    try:
                        os.unlink(p)
                    except OSError:
                        pass

        for label, upper, expect_ct in (("upper", True, upper_ct), ("lower", False, lower_ct)):
            enc = php_urlencode(plain, upper).encode("utf-8")
            ct = openssl_aes(enc, True, akey, aiv)
            ok(f"OpenSSL AES encrypt {label}", base64.b64encode(ct).decode() == expect_ct, base64.b64encode(ct).decode()[:40])
            pt = openssl_aes(base64.b64decode(expect_ct), False, akey, aiv)
            ok(f"OpenSSL AES decrypt {label}", urllib.parse.unquote_plus(pt.decode("utf-8")) == plain, pt[:40])
        print("NOTE used OpenSSL backend (cryptography not installed)")
        print("FAILED" if FAILED else "ALL PASS")
        return 1 if FAILED else 0

    def aes_encrypt(text: str, upper: bool) -> str:
        data = php_urlencode(text, upper).encode("utf-8")
        padder = PKCS7(128).padder()
        padded = padder.update(data) + padder.finalize()
        enc = Cipher(algorithms.AES(akey), modes.CBC(aiv)).encryptor()
        return base64.b64encode(enc.update(padded) + enc.finalize()).decode()

    def aes_decrypt(b64: str) -> str:
        raw = base64.b64decode(b64)
        dec = Cipher(algorithms.AES(akey), modes.CBC(aiv)).decryptor()
        padded = dec.update(raw) + dec.finalize()
        unpadder = PKCS7(128).unpadder()
        data = unpadder.update(padded) + unpadder.finalize()
        return urllib.parse.unquote_plus(data.decode("utf-8"))

    ok("Python AES encrypt upper", aes_encrypt(plain, True) == upper_ct, aes_encrypt(plain, True)[:40])
    ok("Python AES encrypt lower", aes_encrypt(plain, False) == lower_ct, aes_encrypt(plain, False)[:40])
    ok("Python AES decrypt upper", aes_decrypt(upper_ct) == plain, aes_decrypt(upper_ct))
    ok("Python AES decrypt lower", aes_decrypt(lower_ct) == plain, aes_decrypt(lower_ct))

    # 與 tool-core 再對一次：讀 Node 測試輸出不是必須；這裡再驗證中文 round-trip
    zh = json.dumps({"ItemName": "促銷方案", "Amt": "100"}, ensure_ascii=False, separators=(",", ":"))
    # 使用原文（非 dumps）以符合「不重排」精神
    zh = '{"ItemName":"促銷方案","Amt":"100"}'
    back = aes_decrypt(aes_encrypt(zh, True))
    ok("Python AES Chinese round-trip", back == zh, back)

    print("FAILED" if FAILED else "ALL PASS")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
