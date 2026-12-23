---
title: 綠界 CheckMacValue SHA-256 驗簽失敗 6 大原因與 Python／Node.js／PHP 除錯實錄
slug: ecpay-checkmacvalue-sha256-debug
description: 完整拆解綠界 ECPay CheckMacValue 產生流程：不分大小寫排序、.NET 風格 URL encode、SHA-256 轉大寫，整理驗簽失敗 6 大原因，並附 Python、Node.js、PHP 三種語言結果一致的可執行範例與測試向量。
date: 2026-12-24
updated: 2026-12-24
tags: 綠界 CheckMacValue, ECPay 檢查碼, SHA-256 驗簽, CheckMacValue 錯誤, URL encode .NET, 金流 Webhook 驗簽
draft: false
---
綠界 ECPay 金流在建立訂單、接收付款結果通知時，都會帶上一個 `CheckMacValue` 檢查碼。它的用途是讓雙方確認「這包參數在傳遞途中沒有被改過，而且確實來自持有同一組 `HashKey`／`HashIV` 的一方」。實務上最常聽到的錯誤就是「CheckMacValue Error」，但這個訊息只告訴你結果不一致，不會告訴你是哪一步算錯。

這篇把 CheckMacValue 的產生流程逐步拆開，整理 6 個最常見的失敗原因，並提供 Python、Node.js 與 PHP 三種語言的完整實作。三份程式碼使用同一組固定測試向量，輸出的 CheckMacValue 完全相同，可以直接拿來和你自己的實作比對。綠界的規則與文件會更新，欄位與細節**以綠界官方技術文件最新版本為準**。

如果你已經串過綠界電子發票，AES 加密那一段的觀念可以先看 [綠界電子發票 API 串接教學](/articles/ecpay-einvoice-api-tutorial/)。CheckMacValue 用的是雜湊簽章，不是 AES 加密，兩者不要混在一起除錯。

## CheckMacValue 產生流程：六個步驟

以下流程依綠界「檢查碼機制說明」整理，順序不能調換：

1. **排除 `CheckMacValue` 本身**：計算時只放其他要傳遞的參數。
2. **依參數名稱 A 到 Z 排序**：比較時不分大小寫，第一個字母相同就比第二個，以此類推；再用 `&` 串成 `key=value` 形式。
3. **前面加上 `HashKey=`，最後加上 `&HashIV=`**。
4. **整串做 URL encode**：結果必須符合綠界附錄「URLEncode 轉換表」中的 .NET 編碼規則。
5. **整串轉小寫**。
6. **以 SHA-256 計算雜湊值，再轉成大寫**，就是 `CheckMacValue`。

以綠界官方文件範例為例（`HashKey=pwFHCqoQZGmho4w6`、`HashIV=EkRm7iFT261dpevs`）：

```text
原始參數（排序前）
TradeDesc=促銷方案&PaymentType=aio&MerchantTradeDate=2023/03/12 15:30:23&MerchantTradeNo=ecpay20230312153023&MerchantID=3002607&ReturnURL=https://www.ecpay.com.tw/receive.php&ItemName=Apple iphone 15&TotalAmount=30000&ChoosePayment=ALL&EncryptType=1

(2) 排序後
ChoosePayment=ALL&EncryptType=1&ItemName=Apple iphone 15&MerchantID=3002607&MerchantTradeDate=2023/03/12 15:30:23&MerchantTradeNo=ecpay20230312153023&PaymentType=aio&ReturnURL=https://www.ecpay.com.tw/receive.php&TotalAmount=30000&TradeDesc=促銷方案

(3) 加上 HashKey 與 HashIV
HashKey=pwFHCqoQZGmho4w6&ChoosePayment=ALL&...&TradeDesc=促銷方案&HashIV=EkRm7iFT261dpevs

(4)(5) URL encode 後轉小寫
hashkey%3dpwfhcqoqzgmho4w6%26choosepayment%3dall%26encrypttype%3d1%26itemname%3dapple+iphone+15%26...%26hashiv%3dekrm7ift261dpevs

(6) SHA-256 後轉大寫
6C51C9E6888DE861FD62FB1DD17029FC742634498FD813DC43D4243B5685B840
```

這個官方範例的最終值 `6C51C9E6888DE861FD62FB1DD17029FC742634498FD813DC43D4243B5685B840`，就是你檢查自己實作是否正確的第一個測試向量。

### .NET 風格 URL encode 到底差在哪裡

大多數 CheckMacValue 錯誤都出在第 4 步。各語言內建的 URL encode 函式規則不同，綠界要求的結果接近 .NET 的 `HttpUtility.UrlEncode`，重點如下：

| 字元 | 常見語言內建結果 | 綠界要求（.NET 風格） | 需要處理的語言 |
| --- | --- | --- | --- |
| 空白 | `%20`（`encodeURIComponent`、`rawurlencode`） | `+` | Node.js 需把 `%20` 換成 `+` |
| `-` `_` `.` | PHP `urlencode` 不編碼；Python `quote_plus` 不編碼 | 保持原字元 | 通常不用處理 |
| `!` `*` `(` `)` | PHP `urlencode`、Python `quote_plus` 會編成 `%21` `%2a` `%28` `%29` | 保持原字元 | PHP、Python 要轉回原字元 |
| `~` | Python `quote_plus`、Node `encodeURIComponent` 不編碼 | `%7e` | Python、Node.js 要把 `~` 換成 `%7e` |
| `'` | Node `encodeURIComponent` 不編碼 | `%27` | Node.js 要把 `'` 換成 `%27` |
| 百分比編碼的英文字母 | 多為大寫，例如 `%3D` | 小寫，例如 `%3d` | 全部轉小寫 |

官方 PHP 範例的做法是先 `urlencode()`，再依序把 `%2d`、`%5f`、`%2e`、`%21`、`%2a`、`%28`、`%29` 轉回 `- _ . ! * ( )`，最後 `strtolower()`。其他語言要依自己的編碼規則補上對應的替換。

這裡有一個容易忽略的細節：PHP 的 `urlencode()` 輸出的百分比編碼是**大寫**，例如 `*` 會變成 `%2A`。如果照字面用小寫的 `%2a` 去替換，再轉小寫，`%2a` 會原封不動留在字串裡，含 `*` 的商品名稱就會驗簽失敗。比較穩的寫法是**先 `strtolower()`，再做字元替換**，本文的 PHP 範例就是這樣寫。想直接觀察某個字串在編碼前後的差異，可以用 [URL Encode／Decode 工具](/tools/url-encode-decode/)。

## 驗簽失敗 6 大原因

### 原因 1：各語言 URL encode 規則不同

這是最常見的原因。症狀通常是：商品名稱只有英數字時驗簽成功，一旦商品名稱出現括號、驚嘆號或中文就失敗。例如 `ItemName=鍵盤(黑)`，PHP `urlencode` 會把括號編成 `%28`、`%29`，若沒有轉回原字元，算出來的雜湊就和綠界不同。

除錯方法：把「加上 HashKey／HashIV 後、URL encode 前」與「URL encode 並轉小寫後」兩段字串都印出來，逐字比對。`~` 與 `'` 特別容易被忽略，因為官方 PHP 範例的替換清單沒有列出這兩個字元。

### 原因 2：空值欄位處理錯誤，或把 `CheckMacValue` 本身算進去

有兩個方向的錯誤：

- **把收到的 `CheckMacValue` 也放進計算**：驗證回傳資料時，一定要先把 `CheckMacValue` 從參數字典移除，再計算。
- **空值欄位的取捨不一致**：綠界送來的通知可能包含值為空字串的欄位，例如 `CustomField1=`。這種欄位仍然要參與計算，不能因為值是空的就刪掉。反過來，如果你的程式把不存在的欄位補成 `None`、`null` 或 `undefined` 再串成字串，也會算出不同結果。

原則是：**綠界實際傳來哪些欄位，就用哪些欄位計算**；不要自行增刪。

### 原因 3：排序方式錯誤或大小寫敏感

綠界要求依參數名稱 A 到 Z 排序，而且不分大小寫。若使用區分大小寫的排序（例如直接用 ASCII 排序），大寫字母會排在小寫字母前面，當參數名稱同時出現不同大小寫開頭時，順序就可能不同。

另外要注意排序的對象是「參數名稱」，不是整段 `key=value`。多數情況下兩者結果相同，但參數名稱互為前綴時（例如 `Item` 與 `ItemName`），用整段字串排序可能因為 `=` 與後續字元的比較而出現差異。

### 原因 4：`EncryptType=1` 與 MD5 混用

目前綠界全方位金流的 CheckMacValue 使用 SHA-256。舊版文件或舊外掛可能仍使用 MD5，或在建立訂單時沒有帶 `EncryptType=1`。如果你拿 MD5 的程式碼去驗 SHA-256 的通知，結果一定不一致，而且 MD5 輸出是 32 個十六進位字元，SHA-256 是 64 個，可以直接從長度判斷。

`EncryptType` 是否需要帶入、各產品線的規定，以綠界官方文件最新版本為準。

### 原因 5：測試環境與正式環境的 `HashKey`／`HashIV` 混用

測試環境與正式環境各自有商店代號與金鑰。常見情況是：程式碼已經改成正式網址，但環境變數還是測試金鑰；或是本機、測試站、正式站共用同一份設定檔。症狀是所有訂單都驗簽失敗，而不是只有特定商品失敗。

檢查方式：確認「API 網址、`MerchantID`、`HashKey`、`HashIV`」四項屬於同一環境。綠界測試環境公開的測試商店資訊，以官方文件最新版本為準。

### 原因 6：Webhook 表單解析與重複解碼

綠界付款結果通知是以 `application/x-www-form-urlencoded` 格式 POST 到你的 `ReturnURL`。框架通常會自動做一次 URL decode，把 `+` 還原成空白、把 `%XX` 還原成原字元。問題出在：

- **重複解碼**：對已經解碼的值再做一次 `urldecode`，原本內容中的 `+` 可能被當成空白。
- **從原始 body 解析時沒有正確處理 `+`**：有些自製解析器只處理 `%XX`，忘了 `+` 代表空白。
- **讀取 JSON body 的方式處理表單**：如果端點設定成只解析 JSON，表單欄位會全部變成空的。
- **中介層改寫內容**：WAF、快取外掛或反向代理若攔截或改寫 POST，伺服器收到的參數可能不完整。

建議先把收到的原始 body 與解析後的欄位記錄下來（不要記錄金鑰），再用 [Webhook Payload 檢視器](/tools/webhook-inspector/) 檢查欄位是否完整。若錯誤訊息看不懂，可以搭配 [API 錯誤代碼查詢](/tools/api-error-codes/) 對照。

## Python 實作

```python
import hashlib
import hmac
from urllib.parse import quote_plus

# 綠界官方文件「檢查碼機制說明」的範例金鑰（僅供測試）
DOC_HASH_KEY = "pwFHCqoQZGmho4w6"
DOC_HASH_IV = "EkRm7iFT261dpevs"


def ecpay_url_encode(source: str) -> str:
    """轉成綠界要求的 .NET 風格 URL encode（小寫）。"""
    encoded = quote_plus(source).lower()
    for old, new in (("%2d", "-"), ("%5f", "_"), ("%2e", "."),
                     ("%21", "!"), ("%2a", "*"), ("%28", "("), ("%29", ")")):
        encoded = encoded.replace(old, new)
    # Python 的 quote_plus 不會編碼 ~，但 .NET 風格要編成 %7e
    return encoded.replace("~", "%7e")


def generate_check_mac_value(params: dict, hash_key: str, hash_iv: str) -> str:
    items = [(k, v) for k, v in params.items() if k.lower() != "checkmacvalue"]
    items.sort(key=lambda kv: kv[0].lower())
    raw = "HashKey=" + hash_key
    for key, value in items:
        raw += "&" + key + "=" + ("" if value is None else str(value))
    raw += "&HashIV=" + hash_iv
    encoded = ecpay_url_encode(raw)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest().upper()


def verify_check_mac_value(params: dict, hash_key: str, hash_iv: str) -> bool:
    received = str(params.get("CheckMacValue", ""))
    expected = generate_check_mac_value(params, hash_key, hash_iv)
    return hmac.compare_digest(received.upper(), expected)


VECTOR_DOC = {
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

VECTOR_SPECIAL = {
    "MerchantID": "3002607",
    "MerchantTradeNo": "TEST20261224001",
    "MerchantTradeDate": "2026/12/24 02:30:00",
    "PaymentType": "aio",
    "TotalAmount": "1280",
    "TradeDesc": "測試~訂單",
    "ItemName": "鍵盤(黑)!*特價_組-A.B'C D",
    "ReturnURL": "https://example.com/ecpay/notify?src=a+b",
    "ChoosePayment": "Credit",
    "EncryptType": "1",
    "CustomField1": "",
}

if __name__ == "__main__":
    doc_mac = generate_check_mac_value(VECTOR_DOC, DOC_HASH_KEY, DOC_HASH_IV)
    special_mac = generate_check_mac_value(VECTOR_SPECIAL, DOC_HASH_KEY, DOC_HASH_IV)
    print("python doc     :", doc_mac)
    print("python special :", special_mac)

    assert doc_mac == "6C51C9E6888DE861FD62FB1DD17029FC742634498FD813DC43D4243B5685B840"

    # 帶著 CheckMacValue 的回傳資料，驗證時會自動排除該欄位
    callback = dict(VECTOR_SPECIAL, CheckMacValue=special_mac)
    assert verify_check_mac_value(callback, DOC_HASH_KEY, DOC_HASH_IV)
    tampered = dict(callback, TotalAmount="1")
    assert not verify_check_mac_value(tampered, DOC_HASH_KEY, DOC_HASH_IV)
    print("python verify  : ok")
```

## Node.js 實作

```javascript
const crypto = require("node:crypto");

// 綠界官方文件「檢查碼機制說明」的範例金鑰（僅供測試）
const DOC_HASH_KEY = "pwFHCqoQZGmho4w6";
const DOC_HASH_IV = "EkRm7iFT261dpevs";

function ecpayUrlEncode(source) {
  return encodeURIComponent(source)
    .replace(/%20/g, "+") // 空白要是 +，不是 %20
    .replace(/~/g, "%7e") // encodeURIComponent 不會編碼 ~
    .replace(/'/g, "%27") // encodeURIComponent 不會編碼 '
    .toLowerCase();
}

function generateCheckMacValue(params, hashKey, hashIv) {
  const entries = Object.entries(params).filter(
    ([key]) => key.toLowerCase() !== "checkmacvalue",
  );
  entries.sort(([a], [b]) => {
    const x = a.toLowerCase();
    const y = b.toLowerCase();
    return x < y ? -1 : x > y ? 1 : 0;
  });
  let raw = "HashKey=" + hashKey;
  for (const [key, value] of entries) {
    raw += "&" + key + "=" + (value === null || value === undefined ? "" : String(value));
  }
  raw += "&HashIV=" + hashIv;
  return crypto.createHash("sha256").update(ecpayUrlEncode(raw), "utf8").digest("hex").toUpperCase();
}

function verifyCheckMacValue(params, hashKey, hashIv) {
  const received = String(params.CheckMacValue || "").toUpperCase();
  const expected = generateCheckMacValue(params, hashKey, hashIv);
  const a = Buffer.from(received);
  const b = Buffer.from(expected);
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}

const VECTOR_DOC = {
  TradeDesc: "促銷方案",
  PaymentType: "aio",
  MerchantTradeDate: "2023/03/12 15:30:23",
  MerchantTradeNo: "ecpay20230312153023",
  MerchantID: "3002607",
  ReturnURL: "https://www.ecpay.com.tw/receive.php",
  ItemName: "Apple iphone 15",
  TotalAmount: "30000",
  ChoosePayment: "ALL",
  EncryptType: "1",
};

const VECTOR_SPECIAL = {
  MerchantID: "3002607",
  MerchantTradeNo: "TEST20261224001",
  MerchantTradeDate: "2026/12/24 02:30:00",
  PaymentType: "aio",
  TotalAmount: "1280",
  TradeDesc: "測試~訂單",
  ItemName: "鍵盤(黑)!*特價_組-A.B'C D",
  ReturnURL: "https://example.com/ecpay/notify?src=a+b",
  ChoosePayment: "Credit",
  EncryptType: "1",
  CustomField1: "",
};

const assert = require("node:assert/strict");
const docMac = generateCheckMacValue(VECTOR_DOC, DOC_HASH_KEY, DOC_HASH_IV);
const specialMac = generateCheckMacValue(VECTOR_SPECIAL, DOC_HASH_KEY, DOC_HASH_IV);
console.log("node   doc     :", docMac);
console.log("node   special :", specialMac);
assert.equal(docMac, "6C51C9E6888DE861FD62FB1DD17029FC742634498FD813DC43D4243B5685B840");

const callback = { ...VECTOR_SPECIAL, CheckMacValue: specialMac };
assert.equal(verifyCheckMacValue(callback, DOC_HASH_KEY, DOC_HASH_IV), true);
assert.equal(verifyCheckMacValue({ ...callback, TotalAmount: "1" }, DOC_HASH_KEY, DOC_HASH_IV), false);
console.log("node   verify  : ok");

module.exports = { ecpayUrlEncode, generateCheckMacValue, verifyCheckMacValue };
```

Node.js 排序刻意使用字串比較而不是 `localeCompare`，避免語系設定影響順序。接收 Webhook 時，可以用 `new URLSearchParams(rawBody)` 解析表單，它會正確處理 `+` 與 `%XX`，解析後不要再做一次 decode。

## PHP 實作

```php
<?php
declare(strict_types=1);

// 綠界官方文件「檢查碼機制說明」的範例金鑰（僅供測試）
const DOC_HASH_KEY = 'pwFHCqoQZGmho4w6';
const DOC_HASH_IV = 'EkRm7iFT261dpevs';

function ecpay_url_encode(string $source): string
{
    // PHP urlencode 會把空白編成 +，並把 ~ 編成 %7E，符合 .NET 風格
    // 先轉小寫：PHP urlencode 輸出的百分比編碼是大寫（例如 %2A），
    // 若先替換再轉小寫，'%2a' 會比對不到而漏掉 *
    $encoded = strtolower(urlencode($source));
    $encoded = str_replace('%2d', '-', $encoded);
    $encoded = str_replace('%5f', '_', $encoded);
    $encoded = str_replace('%2e', '.', $encoded);
    $encoded = str_replace('%21', '!', $encoded);
    $encoded = str_replace('%2a', '*', $encoded);
    $encoded = str_replace('%28', '(', $encoded);
    $encoded = str_replace('%29', ')', $encoded);
    return $encoded;
}

function generate_check_mac_value(array $params, string $hashKey, string $hashIv): string
{
    $filtered = [];
    foreach ($params as $key => $value) {
        if (strcasecmp((string) $key, 'CheckMacValue') !== 0) {
            $filtered[$key] = $value;
        }
    }
    uksort($filtered, 'strcasecmp');
    $raw = 'HashKey=' . $hashKey;
    foreach ($filtered as $key => $value) {
        $raw .= '&' . $key . '=' . ($value === null ? '' : (string) $value);
    }
    $raw .= '&HashIV=' . $hashIv;
    return strtoupper(hash('sha256', ecpay_url_encode($raw)));
}

function verify_check_mac_value(array $params, string $hashKey, string $hashIv): bool
{
    $received = strtoupper((string) ($params['CheckMacValue'] ?? ''));
    return hash_equals(generate_check_mac_value($params, $hashKey, $hashIv), $received);
}

$vectorDoc = [
    'TradeDesc' => '促銷方案',
    'PaymentType' => 'aio',
    'MerchantTradeDate' => '2023/03/12 15:30:23',
    'MerchantTradeNo' => 'ecpay20230312153023',
    'MerchantID' => '3002607',
    'ReturnURL' => 'https://www.ecpay.com.tw/receive.php',
    'ItemName' => 'Apple iphone 15',
    'TotalAmount' => '30000',
    'ChoosePayment' => 'ALL',
    'EncryptType' => '1',
];

$vectorSpecial = [
    'MerchantID' => '3002607',
    'MerchantTradeNo' => 'TEST20261224001',
    'MerchantTradeDate' => '2026/12/24 02:30:00',
    'PaymentType' => 'aio',
    'TotalAmount' => '1280',
    'TradeDesc' => '測試~訂單',
    'ItemName' => "鍵盤(黑)!*特價_組-A.B'C D",
    'ReturnURL' => 'https://example.com/ecpay/notify?src=a+b',
    'ChoosePayment' => 'Credit',
    'EncryptType' => '1',
    'CustomField1' => '',
];

$docMac = generate_check_mac_value($vectorDoc, DOC_HASH_KEY, DOC_HASH_IV);
$specialMac = generate_check_mac_value($vectorSpecial, DOC_HASH_KEY, DOC_HASH_IV);
echo "php    doc     : {$docMac}\n";
echo "php    special : {$specialMac}\n";
if ($docMac !== '6C51C9E6888DE861FD62FB1DD17029FC742634498FD813DC43D4243B5685B840') {
    fwrite(STDERR, "doc vector mismatch\n");
    exit(1);
}

$callback = $vectorSpecial + ['CheckMacValue' => $specialMac];
$tampered = $callback;
$tampered['TotalAmount'] = '1';
if (!verify_check_mac_value($callback, DOC_HASH_KEY, DOC_HASH_IV) || verify_check_mac_value($tampered, DOC_HASH_KEY, DOC_HASH_IV)) {
    fwrite(STDERR, "verify failed\n");
    exit(1);
}
echo "php    verify  : ok\n";
```

## 三語言測試向量

三份程式碼使用兩組固定測試向量：

| 測試向量 | 內容重點 | 預期 CheckMacValue |
| --- | --- | --- |
| 官方文件範例 | 含中文、空白、網址 | `6C51C9E6888DE861FD62FB1DD17029FC742634498FD813DC43D4243B5685B840` |
| 特殊字元向量 | 含 `~ ! * ( ) _ - . '`、空白、`+`、空值欄位 `CustomField1=` | `A72780D5CDE6CCC2E34583BEE08B26B9C0F1AB8A31D8C6E33120629BAAF9EF2E` |

第二組刻意放入 `~` 與 `'`，因為這兩個字元最容易暴露「某一個語言的編碼規則沒補齊」的問題。如果你的實作在第一組通過、第二組失敗，幾乎可以確定是 URL encode 規則的問題。

建議的比對方式：

1. 先用官方文件範例確認基本流程正確。
2. 再用特殊字元向量確認編碼替換完整。
3. 最後把正式程式收到的通知參數帶入，和你計算的結果比對。也可以直接貼到 [綠界 CheckMacValue 驗算工具](/tools/ecpay-checkmacvalue/)，確認是程式邏輯還是參數內容的問題。

## 實務排錯清單

1. **先比對中間字串**：印出排序後、加上 HashKey／HashIV、URL encode 後三段字串，找出第一個不同的位置。
2. **確認排除 `CheckMacValue`**：驗證回傳時先移除該欄位。
3. **保留空值欄位**：綠界有送來的空字串欄位要參與計算。
4. **確認排序不分大小寫**：排序對象是參數名稱。
5. **確認使用 SHA-256**：輸出應為 64 個大寫十六進位字元。
6. **確認環境成套**：網址、`MerchantID`、`HashKey`、`HashIV` 同一環境。
7. **確認只解碼一次**：表單解析後不要再 `urldecode`。
8. **使用固定時間比較**：比對檢查碼時用 `hmac.compare_digest`、`crypto.timingSafeEqual` 或 `hash_equals`。
9. **驗證成功才更新訂單**：檢查碼不符時不要變更訂單狀態，並記錄原始參數供追查。
10. **驗證成功後仍要做冪等處理**：綠界通知可能重送，同一筆交易只能處理一次。

## 下一步：讓發票與金流串接更省時間

CheckMacValue 對不上時，最花時間的是找出到底是排序、編碼還是金鑰的問題。你可以先用 [綠界 CheckMacValue 驗算工具](/tools/ecpay-checkmacvalue/) 算出正確結果，再用 [URL Encode／Decode 工具](/tools/url-encode-decode/) 比對編碼差異，並用 [Webhook Payload 檢視器](/tools/webhook-inspector/) 確認收到的通知欄位是否完整。其他免費工具整理在 [開發者工具總覽](/tools/)。

若希望把 CheckMacValue 驗簽、付款通知冪等處理與電子發票開立、作廢、折讓整理成可維護的專案骨架，可詢問 **Starter Kit 套件**。網站目前沒有 Starter Kit 專屬頁面，請到 [串接服務](/services/) 說明你的技術環境。

若金流與發票已經上線、卻持續遇到驗簽失敗或通知遺漏，也可以透過 [串接服務](/services/) 洽詢客製排查與代串接。

本站文章僅供技術參考，不構成法律或稅務意見。
