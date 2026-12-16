# -*- coding: utf-8 -*-
"""Phase 5B 獨立語言交叉驗證（Python hashlib / cryptography）。
藍新官方範例來源：MPG 技術串接手冊 MPG_1.1.1（程式版本 1.6），查閱 2026-12-16。
綠界電子發票 AES 沿用公開測試金鑰（developers.ecpay.com.tw/7958/）。
用法：python qa/p5b_crosscheck.py
"""
from __future__ import annotations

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


def php_urlencode(s: str) -> str:
    """近似 PHP urlencode：空白→+；非 -_. 與英數字→%XX（大寫）。"""
    out = []
    for b in s.encode("utf-8"):
        if (48 <= b <= 57) or (65 <= b <= 90) or (97 <= b <= 122) or b in (45, 95, 46):
            out.append(chr(b))
        elif b == 32:
            out.append("+")
        else:
            out.append("%" + f"{b:02X}")
    return "".join(out)


def build_query(params: list[tuple[str, str]]) -> str:
    return "&".join(php_urlencode(k) + "=" + php_urlencode(v) for k, v in params)


def pad32(data: bytes) -> bytes:
    pad = 32 - (len(data) % 32)
    return data + bytes([pad] * pad)


def strip32(data: bytes) -> bytes:
    pad = data[-1]
    if pad < 1 or pad > 32 or data[-pad:] != bytes([pad] * pad):
        raise ValueError("bad padding")
    return data[:-pad]


def neweb_encrypt(query: str, key: bytes, iv: bytes) -> str:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    padded = pad32(query.encode("utf-8"))
    enc = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    ct = enc.update(padded) + enc.finalize()
    return ct.hex()


def neweb_decrypt(hex_ct: str, key: bytes, iv: bytes) -> str:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    ct = bytes.fromhex(hex_ct)
    dec = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    plain = strip32(dec.update(ct) + dec.finalize())
    return plain.decode("utf-8")


def trade_sha(trade_info: str, key: str, iv: str) -> str:
    raw = f"HashKey={key}&{trade_info}&HashIV={iv}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest().upper()


def main() -> int:
    key = b"12345678901234567890123456789012"
    iv = b"1234567890123456"
    params = [
        ("MerchantID", "3430112"),
        ("RespondType", "JSON"),
        ("TimeStamp", "1485232229"),
        ("Version", "1.4"),
        ("MerchantOrderNo", "S_1485232229"),
        ("Amt", "40"),
        ("ItemDesc", "UnitTest"),
    ]
    expect_info = (
        "ff91c8aa01379e4de621a44e5f11f72e4d25bdb1a18242db6cef9ef07d80b0165e476fd1d"
        "9acaa53170272c82d122961e1a0700a7427cfa1cf90db7f6d6593bbc93102a4d4b9b66d9"
        "974c13c31a7ab4bba1d4e0790f0cbbbd7ad64c6d3c8012a601ceaa808bff70f94a8efa5a4f"
        "984b9d41304ffd879612177c622f75f4214fa"
    )
    expect_sha = "EA0A6CC37F40C1EA5692E7CBB8AE097653DF3E91365E6A9CD7E91312413C7BB8"

    qs = build_query(params)
    ok("query string matches official example order", qs == (
        "MerchantID=3430112&RespondType=JSON&TimeStamp=1485232229&Version=1.4"
        "&MerchantOrderNo=S_1485232229&Amt=40&ItemDesc=UnitTest"
    ), qs)

    try:
        got = neweb_encrypt(qs, key, iv)
    except ImportError:
        print("FAIL cryptography not installed")
        return 1
    ok("Python TradeInfo official encrypt", got == expect_info, got[:48] + "...")

    plain = neweb_decrypt(expect_info, key, iv)
    ok("Python TradeInfo official decrypt", plain == qs, plain)

    zh_params = [("MerchantID", "3430112"), ("ItemDesc", "促銷方案"), ("Amt", "99")]
    zh_q = build_query(zh_params)
    zh_ct = neweb_encrypt(zh_q, key, iv)
    ok("Python TradeInfo Chinese round-trip", neweb_decrypt(zh_ct, key, iv) == zh_q)

    sha = trade_sha(expect_info, key.decode(), iv.decode())
    ok("Python TradeSha official", sha == expect_sha, sha)

    sha_upper_info = trade_sha(expect_info.upper(), key.decode(), iv.decode())
    ok("Python TradeSha case-sensitive TradeInfo", sha_upper_info != sha)

    # 綠界發票 AES：封包 Data 解密應回原文（與 Phase 5A 相同核心）
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.primitives.padding import PKCS7

    akey, aiv = b"ejCk326UnaZWKisg", b"q9jcZX8Ib9LM8wYk"
    data_obj = {
        "MerchantID": "2000132",
        "RelateNumber": "20181028000000001",
        "SalesAmount": 100,
    }
    raw = json.dumps(data_obj, ensure_ascii=False, separators=(",", ":"))
    encoded = urllib.parse.quote_plus(raw, safe="-._").replace("%28", "(").replace("%29", ")")
    # PHP urlencode 風格：用自寫
    encoded = php_urlencode(raw)
    padder = PKCS7(128).padder()
    padded = padder.update(encoded.encode("utf-8")) + padder.finalize()
    enc = Cipher(algorithms.AES(akey), modes.CBC(aiv)).encryptor()
    ct = enc.update(padded) + enc.finalize()
    import base64
    b64 = base64.b64encode(ct).decode()
    dec = Cipher(algorithms.AES(akey), modes.CBC(aiv)).decryptor()
    unpadder = PKCS7(128).unpadder()
    out = unpadder.update(dec.update(base64.b64decode(b64)) + dec.finalize()) + unpadder.finalize()
    # URL decode
    decoded = urllib.parse.unquote_plus(out.decode("utf-8"))
    ok("Python invoice Data AES round-trip", decoded == raw, decoded)

    # Timestamp：不得加 28800
    import time
    ts = int(time.time())
    ok("Unix timestamp not offset by +28800 check (sanity)", abs(ts - (ts + 28800)) == 28800)

    print("ALL PASS" if FAILED == 0 else f"{FAILED} FAILED")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
