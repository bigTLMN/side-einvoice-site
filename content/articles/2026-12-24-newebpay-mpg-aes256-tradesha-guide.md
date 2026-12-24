---
title: 藍新金流 MPG AES-256-CBC TradeInfo 與 TradeSha 完整實作與踩坑清單
slug: newebpay-mpg-aes256-tradesha-guide
description: 逐步說明藍新金流 NewebPay MPG 的 TradeInfo AES-256-CBC 加密、TradeSha SHA-256 簽章、回傳資料驗簽與解密流程，整理 PKCS#7 填充、十六進位大小寫、RespondType、NotifyURL 與 ReturnURL 等常見踩坑，並附 Python 與 Node.js 可執行範例與官方文件測試向量。
date: 2026-12-24
updated: 2026-12-24
tags: 藍新金流 MPG, NewebPay TradeInfo, TradeSha, AES-256-CBC, PKCS7 填充, NotifyURL 背景通知
draft: false
---
藍新金流（NewebPay）的 MPG（Multiple Payment Gateway）是常見的幕前付款頁串接方式。商店把交易參數加密成 `TradeInfo`，再用 SHA-256 產生 `TradeSha`，以 HTML 表單 POST 到藍新金流；消費者付款完成後，藍新金流再把加密過的結果回傳到商店的 `NotifyURL` 或 `ReturnURL`。

這篇依藍新金流「線上交易─幕前支付技術串接手冊」整理加密、簽章、驗簽與解密的完整流程，列出實務上常見的踩坑，並提供 Python 與 Node.js 兩份可執行範例。範例會用官方手冊中的範例金鑰與範例密文驗證，並做加密後解密的來回測試。手冊版本與規格可能更新，欄位、網址與規則**以藍新金流官方文件最新版本為準**。

如果你同時要處理電子發票，藍新 ezPay 電子發票的加密方式與金流不同，可以參考 ezPay 電子發票 API 串接教學。

## MPG 串接流程總覽

1. 商店後端把交易參數組成 URL 查詢字串，例如 `MerchantID=...&RespondType=JSON&TimeStamp=...&Version=...&MerchantOrderNo=...&Amt=...&ItemDesc=...`。
2. 用商店的 `HashKey`（32 位元組）與 `HashIV`（16 位元組）做 **AES-256-CBC** 加密，使用 **PKCS#7** 填充，再把密文轉成**十六進位字串**，就是 `TradeInfo`。
3. 組成 `HashKey=<HashKey>&<TradeInfo>&HashIV=<HashIV>`，做 SHA-256 後轉成**大寫**，就是 `TradeSha`。
4. 以表單 POST 送出 `MerchantID`、`TradeInfo`、`TradeSha`、`Version` 到 MPG 網址。
5. 付款完成後，藍新金流以表單 POST 回傳結果，內容包含 `Status`、`TradeInfo`、`TradeSha` 等欄位。
6. 商店先用收到的 `TradeInfo` 重算 `TradeSha` 並比對，通過後才解密 `TradeInfo`，取得交易結果。

測試與正式環境的 MPG 網址不同，手冊列出的測試串接網址為 `https://ccore.newebpay.com/MPG/mpg_gateway`，正式串接網址為 `https://core.newebpay.com/MPG/mpg_gateway`。實際網址以官方文件最新版本為準。

## 步驟一：組成請求字串

請求字串是一般的 URL 查詢字串，參數值需要經過 URL encode。以 PHP 為例，官方範例使用 `http_build_query()`，它會把空白編成 `+`。其他語言要注意：

- Node.js 的 `URLSearchParams` 編碼結果與 PHP `http_build_query` 大致接近，但 `~` 會保持原字元；PHP `http_build_query` 預設使用 `urlencode` 規則，會把 `~` 編成 `%7E`。商品描述若可能包含特殊字元，建議避免使用容易造成差異的符號，或先確認對方能正確解讀。
- Python 可以用 `urllib.parse.urlencode()`，預設同樣把空白編成 `+`。

`MerchantOrderNo` 是商店訂單編號，必須在商店內唯一；`TimeStamp` 是 Unix 時間戳記。這兩個欄位的格式與長度限制以官方文件為準。

## 步驟二：AES-256-CBC 加密產生 TradeInfo

官方手冊範例金鑰（僅供測試）：

```text
HashKey = Fs5cX1TGqYM2PpdbE14a9H83YQSQF5jn   （32 位元組）
HashIV  = C6AcmfqJILwgnhIP                   （16 位元組）
```

官方手冊範例請求字串：

```text
MerchantID=MS127874575&RespondType=String&TimeStamp=1695795410&Version=2.0&MerchantOrderNo=Vanespl_ec_1695795410&Amt=30&ItemDesc=test&NotifyURL=https%3A%2F%2Fwebhook.site%2Fd4db5ad1-2278-466a-9d66-78585c0dbadb
```

加密後的 `TradeInfo`（十六進位，官方手冊範例值）：

```text
f79eac33c4f3245d58f17b544c5d38b09457a6d77e77bae6f10fcc7236fe153ccef1a80001c0746afc063a7570f80ad970d8a32c72332c9ec5547410188007876bdca2bafa52d07d31b6b183f2204d6e4feee6d245e286ab198cf95422ad5843c7696fc943cbb65979ad207607d4b5d97dac4a90ccd5e7a37adb7d7062e838be09d94e8c5dfa145c048e17feabe58c2e310792f0f50f5af32961ffb07ff6649ae1021ad558242551de5f09316e3182e198775e5d1ad5b66a70be290004de750fa85d86b0c2f087b40005d89e048be2ab6fd83f1c522494c093426a10a1f73fe4
```

重點：

- 金鑰長度必須正確。`HashKey` 不是 32 位元組、`HashIV` 不是 16 位元組時，加密函式會直接丟出錯誤，或在某些語言被自動補齊而產生錯誤密文。
- 填充方式是 PKCS#7。Python 的 `cryptography` 需要自行補上填充；Node.js `crypto` 預設就會使用 PKCS#7。
- 輸出是十六進位，不是 Base64。官方範例使用小寫十六進位。

## 步驟三：SHA-256 產生 TradeSha

```text
HashKey=Fs5cX1TGqYM2PpdbE14a9H83YQSQF5jn&<TradeInfo>&HashIV=C6AcmfqJILwgnhIP
→ SHA-256 → 轉大寫
= 84E4D9F96537E029F8450BE1E759080F9AF6995921B7F6F9AAFDDD2C36E7B287
```

`TradeSha` 的組成順序固定為 `HashKey=`、`TradeInfo`、`HashIV=`，中間用 `&` 連接。這裡的 `TradeInfo` 是**加密後的十六進位字串**，而且要和實際送出的字串完全一致，包括大小寫。

## 步驟四與五：接收 NotifyURL／ReturnURL 回傳

付款完成後，藍新金流回傳的表單內容類似：

```text
Status=SUCCESS&MerchantID=MS127874575&Version=2.0&TradeInfo=<十六進位密文>&TradeSha=<大寫 SHA-256>
```

官方手冊的回傳範例中，`TradeInfo` 解密後是一段 URL 查詢字串：

```text
Status=SUCCESS&Message=%E6%8E%88%E6%AC%8A%E6%88%90%E5%8A%9F&MerchantID=MS127874575&Amt=30&TradeNo=23092714215835071&MerchantOrderNo=Vanespl_ec_1695795668&RespondType=String&IP=123.51.237.115&EscrowBank=HNCB&PaymentType=CREDIT&RespondCode=00&Auth=115468&Card6No=400022&Card4No=1111&Exp=2609&AuthBank=KGI&TokenUseStatus=0&InstFirst=0&InstEach=0&Inst=0&ECI=&PayTime=2023-09-27+14%3A21%3A59&PaymentMethod=CREDIT
```

對應的 `TradeSha` 為 `C80876AEBAC0036268C0E240E5BFF69C0470DE9606EEE083C5C8DD64FDB3347A`。

處理順序建議如下：

1. 解析表單欄位，取得 `Status`、`TradeInfo`、`TradeSha`。
2. 用收到的 `TradeInfo` 原文重算 `TradeSha`，以固定時間比較函式比對。不一致就拒絕，不要解密。
3. 驗簽通過後才解密 `TradeInfo`。
4. 依 `RespondType` 解析解密後的內容：`String` 是 URL 查詢字串，`JSON` 是 JSON 格式。
5. 確認 `Status`、金額、`MerchantOrderNo` 與資料庫中的訂單一致，再以冪等方式更新訂單。

先驗簽再解密的好處是：被竄改或不是來自藍新金流的資料，在解密前就會被擋下，也能避免對無效密文做解密時產生難以判讀的錯誤。

## Python 實作

```python
import hashlib
import hmac
import json
from urllib.parse import parse_qsl, urlencode

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

# 藍新金流官方手冊範例金鑰（僅供測試）
DOC_HASH_KEY = "Fs5cX1TGqYM2PpdbE14a9H83YQSQF5jn"
DOC_HASH_IV = "C6AcmfqJILwgnhIP"


def _check_key_iv(hash_key: str, hash_iv: str) -> tuple[bytes, bytes]:
    key = hash_key.encode("utf-8")
    iv = hash_iv.encode("utf-8")
    if len(key) != 32:
        raise ValueError("HashKey 必須是 32 位元組")
    if len(iv) != 16:
        raise ValueError("HashIV 必須是 16 位元組")
    return key, iv


def build_query(params: dict) -> str:
    return urlencode(params)


def encrypt_trade_info(plain: str, hash_key: str, hash_iv: str) -> str:
    key, iv = _check_key_iv(hash_key, hash_iv)
    padder = padding.PKCS7(128).padder()
    padded = padder.update(plain.encode("utf-8")) + padder.finalize()
    enc = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    return (enc.update(padded) + enc.finalize()).hex()


def decrypt_trade_info(trade_info_hex: str, hash_key: str, hash_iv: str) -> str:
    key, iv = _check_key_iv(hash_key, hash_iv)
    raw = bytes.fromhex(trade_info_hex.strip())
    dec = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    padded = dec.update(raw) + dec.finalize()
    unpadder = padding.PKCS7(128).unpadder()
    return (unpadder.update(padded) + unpadder.finalize()).decode("utf-8")


def make_trade_sha(trade_info_hex: str, hash_key: str, hash_iv: str) -> str:
    source = f"HashKey={hash_key}&{trade_info_hex}&HashIV={hash_iv}"
    return hashlib.sha256(source.encode("utf-8")).hexdigest().upper()


def verify_trade_sha(trade_info_hex: str, trade_sha: str, hash_key: str, hash_iv: str) -> bool:
    expected = make_trade_sha(trade_info_hex, hash_key, hash_iv)
    return hmac.compare_digest(expected, trade_sha.strip().upper())


def parse_callback(form: dict, hash_key: str, hash_iv: str) -> dict:
    """先驗證 TradeSha，通過後才解密 TradeInfo。"""
    trade_info = form["TradeInfo"]
    if not verify_trade_sha(trade_info, form.get("TradeSha", ""), hash_key, hash_iv):
        raise ValueError("TradeSha 驗證失敗")
    plain = decrypt_trade_info(trade_info, hash_key, hash_iv)
    if plain.lstrip().startswith("{"):
        return json.loads(plain)
    return dict(parse_qsl(plain, keep_blank_values=True))


DOC_REQUEST = (
    "MerchantID=MS127874575&RespondType=String&TimeStamp=1695795410&Version=2.0"
    "&MerchantOrderNo=Vanespl_ec_1695795410&Amt=30&ItemDesc=test"
    "&NotifyURL=https%3A%2F%2Fwebhook.site%2Fd4db5ad1-2278-466a-9d66-78585c0dbadb"
)
DOC_REQUEST_TRADE_INFO = (
    "f79eac33c4f3245d58f17b544c5d38b09457a6d77e77bae6f10fcc7236fe153ccef1a80001c0746afc063a7570"
    "f80ad970d8a32c72332c9ec5547410188007876bdca2bafa52d07d31b6b183f2204d6e4feee6d245e286ab198c"
    "f95422ad5843c7696fc943cbb65979ad207607d4b5d97dac4a90ccd5e7a37adb7d7062e838be09d94e8c5dfa145"
    "c048e17feabe58c2e310792f0f50f5af32961ffb07ff6649ae1021ad558242551de5f09316e3182e198775e5d1"
    "ad5b66a70be290004de750fa85d86b0c2f087b40005d89e048be2ab6fd83f1c522494c093426a10a1f73fe4"
)
DOC_REQUEST_TRADE_SHA = "84E4D9F96537E029F8450BE1E759080F9AF6995921B7F6F9AAFDDD2C36E7B287"

DOC_NOTIFY_TRADE_INFO = (
    "ee11d1501e6dc8433c75988258f2343d11f4d0a423be672e8e02aaf373c53c2363aeffdb4992579693277359b3"
    "e449ebe644d2075fdfbc10150b1c40e7d24cb215febefdb85b16a5cde449f6b06c58a5510d31e8d34c95284d45"
    "9ae4b52afc1509c2800976a5c0b99ef24cfd28a2dfc8004215a0c98a1d3c77707773c2f2132f9a9a4ce3475cb8"
    "88c2ad372485971876f8e2fec0589927544c3463d30c785c2d3bd947c06c8c33cf43e131f57939e1f7e3b3d8c3"
    "f08a84f34ef1a67a08efe177f1e663ecc6bedc7f82640a1ced807b548633cfa72d060864271ec79854ee2f5a17"
    "0aa902000e7c61d1269165de330fce7d10663d1668c711571776365bfdcd7ddc915dcb90d31a9f27af9b79a443"
    "ca8302e508b0dbaac817d44cfc44247ae613075dde4ac960f1bdff4173b915e4344bc4567bd32e86be7d796e6d"
    "9b9cf20476e4996e98ccc315f1ed03a34139f936797d971f2a3f90bc18f8a155a290bcbcf04f4277171c305bf5"
    "54f5cba243154b30082748a81f2e5aa432ef9950cc9668cd4330ef7c37537a6dcb5e6ef01b4eca9705e4b097cf"
    "6913ee96e81d0389e5f775"
)
DOC_NOTIFY_TRADE_SHA = "C80876AEBAC0036268C0E240E5BFF69C0470DE9606EEE083C5C8DD64FDB3347A"

if __name__ == "__main__":
    # 1. 官方範例請求：加密結果與 TradeSha 必須和手冊一致
    trade_info = encrypt_trade_info(DOC_REQUEST, DOC_HASH_KEY, DOC_HASH_IV)
    trade_sha = make_trade_sha(trade_info, DOC_HASH_KEY, DOC_HASH_IV)
    print("python request TradeInfo match:", trade_info == DOC_REQUEST_TRADE_INFO)
    print("python request TradeSha       :", trade_sha)
    assert trade_info == DOC_REQUEST_TRADE_INFO
    assert trade_sha == DOC_REQUEST_TRADE_SHA

    # 2. 官方範例回傳：先驗簽，再解密
    result = parse_callback(
        {"Status": "SUCCESS", "TradeInfo": DOC_NOTIFY_TRADE_INFO, "TradeSha": DOC_NOTIFY_TRADE_SHA},
        DOC_HASH_KEY,
        DOC_HASH_IV,
    )
    print("python notify MerchantOrderNo :", result["MerchantOrderNo"], "Amt:", result["Amt"])
    assert result["Status"] == "SUCCESS"
    assert result["MerchantOrderNo"] == "Vanespl_ec_1695795668"
    assert result["Amt"] == "30"

    # 3. 竄改 TradeSha 或 TradeInfo 都必須被拒絕
    for bad in (
        {"TradeInfo": DOC_NOTIFY_TRADE_INFO, "TradeSha": "00" * 32},
        {"TradeInfo": DOC_NOTIFY_TRADE_INFO[:-2] + "00", "TradeSha": DOC_NOTIFY_TRADE_SHA},
    ):
        try:
            parse_callback(bad, DOC_HASH_KEY, DOC_HASH_IV)
        except ValueError:
            pass
        else:
            raise AssertionError("竄改資料不應通過驗證")

    # 4. 來回測試：不同長度的明文（含剛好 16 位元組倍數）都要能還原
    for n in range(1, 40):
        params = {
            "MerchantID": "MS127874575",
            "RespondType": "JSON",
            "TimeStamp": "1798043400",
            "Version": "2.3",
            "MerchantOrderNo": "ORDER" + "X" * n,
            "Amt": "1280",
            "ItemDesc": "鍵盤 黑色",
        }
        plain = build_query(params)
        ti = encrypt_trade_info(plain, DOC_HASH_KEY, DOC_HASH_IV)
        ts = make_trade_sha(ti, DOC_HASH_KEY, DOC_HASH_IV)
        back = parse_callback({"TradeInfo": ti, "TradeSha": ts}, DOC_HASH_KEY, DOC_HASH_IV)
        assert back["MerchantOrderNo"] == params["MerchantOrderNo"]
        assert back["ItemDesc"] == "鍵盤 黑色"
    print("python round-trip             : ok (39 cases)")

    # 5. JSON 格式回傳解析
    json_plain = json.dumps({"Status": "SUCCESS", "Result": {"MerchantOrderNo": "ORDERJSON1", "Amt": 500}}, ensure_ascii=False)
    ti = encrypt_trade_info(json_plain, DOC_HASH_KEY, DOC_HASH_IV)
    ts = make_trade_sha(ti, DOC_HASH_KEY, DOC_HASH_IV)
    parsed = parse_callback({"TradeInfo": ti, "TradeSha": ts}, DOC_HASH_KEY, DOC_HASH_IV)
    assert parsed["Result"]["MerchantOrderNo"] == "ORDERJSON1"
    print("python json respond           : ok")
```

## Node.js 實作

```javascript
const crypto = require("node:crypto");
const assert = require("node:assert/strict");

// 藍新金流官方手冊範例金鑰（僅供測試）
const DOC_HASH_KEY = "Fs5cX1TGqYM2PpdbE14a9H83YQSQF5jn";
const DOC_HASH_IV = "C6AcmfqJILwgnhIP";

function checkKeyIv(hashKey, hashIv) {
  const key = Buffer.from(hashKey, "utf8");
  const iv = Buffer.from(hashIv, "utf8");
  if (key.length !== 32) throw new Error("HashKey 必須是 32 位元組");
  if (iv.length !== 16) throw new Error("HashIV 必須是 16 位元組");
  return { key, iv };
}

function buildQuery(params) {
  return new URLSearchParams(params).toString();
}

function encryptTradeInfo(plain, hashKey, hashIv) {
  const { key, iv } = checkKeyIv(hashKey, hashIv);
  const cipher = crypto.createCipheriv("aes-256-cbc", key, iv); // 預設使用 PKCS#7 填充
  return Buffer.concat([cipher.update(plain, "utf8"), cipher.final()]).toString("hex");
}

function decryptTradeInfo(tradeInfoHex, hashKey, hashIv) {
  const { key, iv } = checkKeyIv(hashKey, hashIv);
  const decipher = crypto.createDecipheriv("aes-256-cbc", key, iv); // 預設自動移除 PKCS#7 填充
  return Buffer.concat([
    decipher.update(Buffer.from(tradeInfoHex.trim(), "hex")),
    decipher.final(),
  ]).toString("utf8");
}

function makeTradeSha(tradeInfoHex, hashKey, hashIv) {
  const source = "HashKey=" + hashKey + "&" + tradeInfoHex + "&HashIV=" + hashIv;
  return crypto.createHash("sha256").update(source, "utf8").digest("hex").toUpperCase();
}

function verifyTradeSha(tradeInfoHex, tradeSha, hashKey, hashIv) {
  const a = Buffer.from(makeTradeSha(tradeInfoHex, hashKey, hashIv));
  const b = Buffer.from(String(tradeSha || "").trim().toUpperCase());
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}

function parseCallback(form, hashKey, hashIv) {
  // 先驗證 TradeSha，通過後才解密 TradeInfo
  const tradeInfo = form.TradeInfo;
  if (!verifyTradeSha(tradeInfo, form.TradeSha, hashKey, hashIv)) {
    throw new Error("TradeSha 驗證失敗");
  }
  const plain = decryptTradeInfo(tradeInfo, hashKey, hashIv);
  if (plain.trimStart().startsWith("{")) return JSON.parse(plain);
  return Object.fromEntries(new URLSearchParams(plain));
}

const DOC_REQUEST =
  "MerchantID=MS127874575&RespondType=String&TimeStamp=1695795410&Version=2.0" +
  "&MerchantOrderNo=Vanespl_ec_1695795410&Amt=30&ItemDesc=test" +
  "&NotifyURL=https%3A%2F%2Fwebhook.site%2Fd4db5ad1-2278-466a-9d66-78585c0dbadb";
const DOC_REQUEST_TRADE_INFO =
  "f79eac33c4f3245d58f17b544c5d38b09457a6d77e77bae6f10fcc7236fe153ccef1a80001c0746afc063a7570" +
  "f80ad970d8a32c72332c9ec5547410188007876bdca2bafa52d07d31b6b183f2204d6e4feee6d245e286ab198c" +
  "f95422ad5843c7696fc943cbb65979ad207607d4b5d97dac4a90ccd5e7a37adb7d7062e838be09d94e8c5dfa145" +
  "c048e17feabe58c2e310792f0f50f5af32961ffb07ff6649ae1021ad558242551de5f09316e3182e198775e5d1" +
  "ad5b66a70be290004de750fa85d86b0c2f087b40005d89e048be2ab6fd83f1c522494c093426a10a1f73fe4";
const DOC_REQUEST_TRADE_SHA = "84E4D9F96537E029F8450BE1E759080F9AF6995921B7F6F9AAFDDD2C36E7B287";

const DOC_NOTIFY_TRADE_INFO =
  "ee11d1501e6dc8433c75988258f2343d11f4d0a423be672e8e02aaf373c53c2363aeffdb4992579693277359b3" +
  "e449ebe644d2075fdfbc10150b1c40e7d24cb215febefdb85b16a5cde449f6b06c58a5510d31e8d34c95284d45" +
  "9ae4b52afc1509c2800976a5c0b99ef24cfd28a2dfc8004215a0c98a1d3c77707773c2f2132f9a9a4ce3475cb8" +
  "88c2ad372485971876f8e2fec0589927544c3463d30c785c2d3bd947c06c8c33cf43e131f57939e1f7e3b3d8c3" +
  "f08a84f34ef1a67a08efe177f1e663ecc6bedc7f82640a1ced807b548633cfa72d060864271ec79854ee2f5a17" +
  "0aa902000e7c61d1269165de330fce7d10663d1668c711571776365bfdcd7ddc915dcb90d31a9f27af9b79a443" +
  "ca8302e508b0dbaac817d44cfc44247ae613075dde4ac960f1bdff4173b915e4344bc4567bd32e86be7d796e6d" +
  "9b9cf20476e4996e98ccc315f1ed03a34139f936797d971f2a3f90bc18f8a155a290bcbcf04f4277171c305bf5" +
  "54f5cba243154b30082748a81f2e5aa432ef9950cc9668cd4330ef7c37537a6dcb5e6ef01b4eca9705e4b097cf" +
  "6913ee96e81d0389e5f775";
const DOC_NOTIFY_TRADE_SHA = "C80876AEBAC0036268C0E240E5BFF69C0470DE9606EEE083C5C8DD64FDB3347A";

// 1. 官方範例請求
const tradeInfo = encryptTradeInfo(DOC_REQUEST, DOC_HASH_KEY, DOC_HASH_IV);
const tradeSha = makeTradeSha(tradeInfo, DOC_HASH_KEY, DOC_HASH_IV);
console.log("node   request TradeInfo match:", tradeInfo === DOC_REQUEST_TRADE_INFO);
console.log("node   request TradeSha       :", tradeSha);
assert.equal(tradeInfo, DOC_REQUEST_TRADE_INFO);
assert.equal(tradeSha, DOC_REQUEST_TRADE_SHA);

// 2. 官方範例回傳：先驗簽，再解密
const result = parseCallback(
  { Status: "SUCCESS", TradeInfo: DOC_NOTIFY_TRADE_INFO, TradeSha: DOC_NOTIFY_TRADE_SHA },
  DOC_HASH_KEY,
  DOC_HASH_IV,
);
console.log("node   notify MerchantOrderNo :", result.MerchantOrderNo, "Amt:", result.Amt);
assert.equal(result.Status, "SUCCESS");
assert.equal(result.MerchantOrderNo, "Vanespl_ec_1695795668");
assert.equal(result.Amt, "30");

// 3. 竄改資料必須被拒絕
for (const bad of [
  { TradeInfo: DOC_NOTIFY_TRADE_INFO, TradeSha: "00".repeat(32) },
  { TradeInfo: DOC_NOTIFY_TRADE_INFO.slice(0, -2) + "00", TradeSha: DOC_NOTIFY_TRADE_SHA },
]) {
  assert.throws(() => parseCallback(bad, DOC_HASH_KEY, DOC_HASH_IV), /TradeSha/);
}

// 4. 來回測試
for (let n = 1; n < 40; n++) {
  const params = {
    MerchantID: "MS127874575",
    RespondType: "JSON",
    TimeStamp: "1798043400",
    Version: "2.3",
    MerchantOrderNo: "ORDER" + "X".repeat(n),
    Amt: "1280",
    ItemDesc: "鍵盤 黑色",
  };
  const plain = buildQuery(params);
  const ti = encryptTradeInfo(plain, DOC_HASH_KEY, DOC_HASH_IV);
  const ts = makeTradeSha(ti, DOC_HASH_KEY, DOC_HASH_IV);
  const back = parseCallback({ TradeInfo: ti, TradeSha: ts }, DOC_HASH_KEY, DOC_HASH_IV);
  assert.equal(back.MerchantOrderNo, params.MerchantOrderNo);
  assert.equal(back.ItemDesc, "鍵盤 黑色");
}
console.log("node   round-trip             : ok (39 cases)");

// 5. JSON 格式回傳解析
const jsonPlain = JSON.stringify({ Status: "SUCCESS", Result: { MerchantOrderNo: "ORDERJSON1", Amt: 500 } });
const ti = encryptTradeInfo(jsonPlain, DOC_HASH_KEY, DOC_HASH_IV);
const ts = makeTradeSha(ti, DOC_HASH_KEY, DOC_HASH_IV);
assert.equal(parseCallback({ TradeInfo: ti, TradeSha: ts }, DOC_HASH_KEY, DOC_HASH_IV).Result.Amt, 500);
console.log("node   json respond           : ok");

module.exports = { buildQuery, encryptTradeInfo, decryptTradeInfo, makeTradeSha, verifyTradeSha, parseCallback };
```

## 踩坑清單

### 1. PKCS#7 與 zero padding、手動移除填充

AES-CBC 要求明文長度是 16 位元組的倍數，所以需要填充。藍新金流使用 PKCS#7。官方 PHP 解密範例使用 `OPENSSL_ZERO_PADDING` 解密後，再自行呼叫移除填充的函式；這種寫法如果忘記移除填充，解密結果尾端會多出幾個不可見字元，後續解析或比對就會出錯。

建議直接使用語言內建的 PKCS#7 處理：Python `cryptography` 明確呼叫 padder／unpadder，Node.js `crypto` 預設就會處理。若明文長度剛好是 16 的倍數，PKCS#7 會再補一整個 16 位元組的區塊，自己寫填充邏輯時最容易漏掉這個情況。本文範例的來回測試涵蓋了不同長度，就是為了檢查這一點。

### 2. 十六進位大小寫

`TradeInfo` 是十六進位字串。十六進位解碼本身不分大小寫，但 `TradeSha` 是對 `TradeInfo` **字串本身**做 SHA-256。如果你把收到的小寫 `TradeInfo` 轉成大寫再計算 `TradeSha`，結果就會不同。原則是：**收到什麼就用什麼計算，不要改變大小寫**。`TradeSha` 比對前則可以統一轉成大寫。

### 3. `RespondType=JSON` 與 `String`

`RespondType` 決定回傳內容的格式。解密後如果是 `String`，內容是 URL 查詢字串；如果是 `JSON`，內容是 JSON。程式若固定用其中一種方式解析，換了 `RespondType` 就會解析失敗。建議依內容判斷：去除前面空白後以 `{` 開頭就用 JSON 解析，否則用查詢字串解析。JSON 內容可以用 [JSON 格式化工具](/tools/json-formatter/) 展開檢查。

另外，`String` 格式的內容是 URL 編碼過的，例如中文訊息會是 `%E6%8E%88...`，解析查詢字串時會自動解碼。若解析後又手動 decode 一次，可能改變原本內容。編碼結果可以用 [URL Encode／Decode 工具](/tools/url-encode-decode/) 核對。

### 4. `NotifyURL` 與 `ReturnURL` 的競態與冪等

官方手冊說明，`ReturnURL` 是交易完成後把消費者導回商店頁面用的，可能因消費者關閉瀏覽器或網路中斷而沒有送達，不保證送達；交易結果應以 `NotifyURL` 背景通知為準。手冊也提醒，兩者都會攜帶回傳參數，不要設定成相同網址，否則同一個網址會收到兩次付款完成資訊。

因此商店端要處理：

- **`ReturnURL` 比 `NotifyURL` 早到或晚到**：兩者到達順序不固定，不能假設先後。
- **同一筆交易被處理兩次**：`NotifyURL` 與 `ReturnURL` 都可能觸發更新，必須以 `MerchantOrderNo` 做冪等判斷。
- **只有 `ReturnURL` 到達**：消費者回到商店頁面時，如果訂單仍是未付款，應顯示「付款確認中」，並在背景以查詢 API 確認，而不是直接判定失敗。

`NotifyURL` 的通知端點也要能被外部伺服器呼叫。若網站前面有 Cloudflare、WAF 或快取外掛，應確認背景通知沒有被挑戰或攔截，原始內容可以用 [Webhook Payload 檢視器](/tools/webhook-inspector/) 檢查。

### 5. `TimeStamp` 與 `MerchantOrderNo` 唯一性

`MerchantOrderNo` 重複時，交易可能被拒絕或造成對帳混亂。建議以商店訂單編號加上必要的重試序號產生，並在資料庫加上唯一約束。`TimeStamp` 使用 Unix 時間戳記，注意單位是秒而不是毫秒。格式與長度限制以官方文件為準。

### 6. 測試與正式環境的網址與金鑰

測試環境與正式環境的網址、商店代號、`HashKey`、`HashIV` 都不同。混用時常見症狀是 MPG 頁面直接顯示錯誤，或收到回傳後解密失敗。上線前要成套切換，並確認正式金鑰只存放在伺服器端的環境變數或金鑰管理服務。

### 7. HTTPS、TLS 與防火牆

`NotifyURL` 與 `ReturnURL` 需要能從外部正常連線。常見問題包括：憑證過期或憑證鏈不完整、只開放特定來源卻沒有包含金流服務的來源、伺服器限制 POST 方法、或回傳網址使用了非標準連接埠。官方手冊提到回傳網址只接受 80 與 443 Port。若通知一直沒有收到，先確認端點能從外部以 HTTPS POST 連線，再檢查應用程式日誌。

錯誤代碼的意義可以搭配 [API 錯誤代碼查詢](/tools/api-error-codes/) 與官方文件核對，錯誤代碼內容以官方文件最新版本為準。

## 實務排錯清單

1. 確認 `HashKey` 為 32 位元組、`HashIV` 為 16 位元組，且屬於正確環境。
2. 用官方手冊範例驗證加密結果與 `TradeSha`，確認基本流程正確。
3. 確認 `TradeInfo` 是十六進位，並且計算 `TradeSha` 時沒有改變大小寫。
4. 收到回傳時先驗證 `TradeSha`，通過後才解密。
5. 解密後確認填充已正確移除，尾端沒有多餘字元。
6. 依 `RespondType` 正確解析 `String` 或 `JSON`。
7. 以 `MerchantOrderNo` 做冪等，`NotifyURL` 與 `ReturnURL` 不共用同一個網址。
8. 交易結果以 `NotifyURL` 或查詢 API 為準，不以消費者是否回到商店頁面判斷。
9. 確認 `NotifyURL` 沒有被 WAF、CDN 或快取外掛攔截。
10. 日誌記錄訂單編號與狀態即可，不要記錄 `HashKey`、`HashIV` 或完整卡號資訊。

## 下一步：讓發票與金流串接更省時間

藍新金流 MPG 的問題多半出在填充、十六進位大小寫與回傳格式。你可以先用 [Webhook Payload 檢視器](/tools/webhook-inspector/) 保存回傳原文，用 [JSON 格式化工具](/tools/json-formatter/) 與 [URL Encode／Decode 工具](/tools/url-encode-decode/) 檢查解密後的內容，其他工具整理在 [開發者工具總覽](/tools/)。

若希望把金流簽章、背景通知冪等處理與電子發票開立、作廢、折讓整理成可維護的專案骨架，可詢問 **Starter Kit 套件**。網站目前沒有 Starter Kit 專屬頁面，請到 [串接服務](/services/) 說明你的系統環境。

若需要把藍新金流、超商取貨與電子發票一次整合，或處理正式環境上線後的通知遺漏與對帳問題，也可以透過 [串接服務](/services/) 洽詢客製代串接。

本站文章僅供技術參考，不構成法律或稅務意見。
