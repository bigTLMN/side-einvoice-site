---
title: 綠界金流 CheckMacValue 檢查碼怎麼算？一步步拆解（附 Python、Node.js、PHP 範例）
slug: ecpay-checkmacvalue-guide
description: 綠界全方位金流（AioCheckOut）的 CheckMacValue 檢查碼計算步驟：參數排序、加上 HashKey／HashIV、.NET 風格 URL encode、轉小寫、SHA256、轉大寫，並用官方範例驗證程式碼。
date: 2026-12-16
updated: 2026-12-16
tags: 綠界, 金流, CheckMacValue
---

串綠界全方位金流時，最常卡住的就是 **CheckMacValue（檢查碼）對不上**。這篇依照綠界官方文件的範例，把計算步驟一步步拆開，並附上我們用官方範例驗證過的程式碼。

## CheckMacValue 用在哪裡

- **送出訂單時**：你把付款參數 POST 到綠界的付款網址時，要附上 CheckMacValue，綠界用它確認參數沒有被竄改。
- **收到付款結果時**：綠界把付款結果 POST 到你的 ReturnURL 時也會附上 CheckMacValue，**你必須自己重算一次並比對**，相符才能當成真的付款結果。官方文件特別提醒：未檢查可能造成特店損失。

付款網址（AioCheckOut）：

- 測試環境：`https://payment-stage.ecpay.com.tw/Cashier/AioCheckOut/V5`
- 正式環境：`https://payment.ecpay.com.tw/Cashier/AioCheckOut/V5`

## 計算步驟（以官方範例說明）

官方範例使用的是公開測試特店 `3002607`，HashKey `pwFHCqoQZGmho4w6`、HashIV `EkRm7iFT261dpevs`。

**步驟 1：除了 CheckMacValue 以外的所有參數，依參數名稱 A 到 Z 排序，用 & 串起來**

```text
ChoosePayment=ALL&EncryptType=1&ItemName=Apple iphone 15&MerchantID=3002607&MerchantTradeDate=2023/03/12 15:30:23&MerchantTradeNo=ecpay20230312153023&PaymentType=aio&ReturnURL=https://www.ecpay.com.tw/receive.php&TotalAmount=30000&TradeDesc=促銷方案
```

**步驟 2：最前面加上 HashKey，最後面加上 HashIV**

```text
HashKey=pwFHCqoQZGmho4w6&ChoosePayment=ALL&...&TradeDesc=促銷方案&HashIV=EkRm7iFT261dpevs
```

**步驟 3：整串做 URL encode**（空白變成 `+`，中文變成 %XX）

**步驟 4：全部轉小寫**

**步驟 5：用 SHA256 產生雜湊值**

**步驟 6：轉大寫**，就是 CheckMacValue：

```text
6C51C9E6888DE861FD62FB1DD17029FC742634498FD813DC43D4243B5685B840
```

## 最容易出錯的地方：URL encode 規則

綠界要求 URL encode 的結果要符合官方「.NET 編碼(ecpay)」的轉換表。各語言內建的 encode 函式不一定一樣，官方以 PHP 為例：PHP 的 `urlencode` 會把 `!` 編成 `%21`，但綠界的規則不編碼這個字元，所以要用 `str_replace` 換回來。官方列出需要換回的字元有：`-`、`_`、`.`、`!`、`*`、`(`、`)`。

其他常見錯誤：

- **排序時大小寫的處理**：參數名稱依字母順序比較，建議統一用不分大小寫的方式排序。
- **把 CheckMacValue 自己也算進去**：收到 ReturnURL 時，要先把 CheckMacValue 拿掉再計算。
- **參數值被改過**：例如框架自動去掉前後空白、或商品名稱超過 400 字元被截斷（官方提醒這會導致檢查碼錯誤而掉單）。
- **EncryptType 要固定填 1**，代表使用 SHA256。

## Python 範例

```python
import hashlib
import urllib.parse

def ecpay_check_mac_value(params: dict, hash_key: str, hash_iv: str) -> str:
    items = sorted(
        ((k, v) for k, v in params.items() if k != "CheckMacValue"),
        key=lambda kv: kv[0].lower(),
    )
    raw = "HashKey=" + hash_key + "&" + "&".join(f"{k}={v}" for k, v in items) + "&HashIV=" + hash_iv
    # quote_plus：空白轉 +；safe 保留綠界規則中不編碼的字元
    encoded = urllib.parse.quote_plus(raw, safe="-_.!*()").lower()
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest().upper()
```

## Node.js 範例

```js
const crypto = require("crypto");

function ecpayUrlEncode(s) {
  return encodeURIComponent(s)
    .replace(/%20/g, "+")
    .replace(/'/g, "%27")
    .replace(/~/g, "%7e")
    .toLowerCase();
}

function ecpayCheckMacValue(params, hashKey, hashIV) {
  const raw = Object.keys(params)
    .filter((k) => k !== "CheckMacValue")
    .sort((a, b) => a.toLowerCase().localeCompare(b.toLowerCase()))
    .map((k) => k + "=" + params[k])
    .join("&");
  const encoded = ecpayUrlEncode("HashKey=" + hashKey + "&" + raw + "&HashIV=" + hashIV);
  return crypto.createHash("sha256").update(encoded).digest("hex").toUpperCase();
}
```

上面的 Python 和 Node.js 範例，我們用官方範例參數實際執行，兩者都得到 `6C51C9E6888DE861FD62FB1DD17029FC742634498FD813DC43D4243B5685B840`，與官方文件一致。

## PHP 範例

依照官方文件的 `str_replace` 說明撰寫：

```php
function ecpayCheckMacValue(array $params, string $hashKey, string $hashIV): string {
    unset($params['CheckMacValue']);
    uksort($params, 'strcasecmp');
    $raw = 'HashKey=' . $hashKey;
    foreach ($params as $k => $v) {
        $raw .= '&' . $k . '=' . $v;
    }
    $raw .= '&HashIV=' . $hashIV;
    $encoded = strtolower(urlencode($raw));
    $encoded = str_replace(
        ['%2d', '%5f', '%2e', '%21', '%2a', '%28', '%29'],
        ['-', '_', '.', '!', '*', '(', ')'],
        $encoded
    );
    return strtoupper(hash('sha256', $encoded));
}
```

## 收到付款結果（ReturnURL）時要做的事

1. 取出綠界 POST 過來的所有參數，拿掉 CheckMacValue 後重算，和收到的值比對。
2. 比對相符，再看 `RtnCode`：官方文件說明 **回傳值為 1 才是付款成功**，其餘代碼都是交易異常，要到廠商後台確認後再出貨。
3. 處理完回應純文字 `1|OK` 給綠界。官方提醒：`1|OK` 只是告訴綠界你收到通知，不會改變付款狀態。
4. 注意 `SimulatePaid`：值為 `1` 代表這是從廠商後台發動的**模擬付款**，綠界不會撥款，不要出貨。

另外幾個官方提醒：ReturnURL 只支援 80 和 443 port，不要在網址上指定其他 port；如果網站使用 CDN，ReturnURL 要設定主機本身的網址；ReturnURL 不要和 OrderResultURL 設成同一個位置。

## 參考資料

- [綠界全方位金流：檢查碼機制說明](https://developers.ecpay.com.tw/?p=2902)（官方）
- [綠界全方位金流：產生訂單](https://developers.ecpay.com.tw/?p=2862)（官方）
- [綠界全方位金流：付款結果通知](https://developers.ecpay.com.tw/?p=2878)（官方）
- [綠界全方位金流：介接注意事項](https://developers.ecpay.com.tw/?p=2858)（官方）
- [綠界全方位金流：測試介接資訊](https://developers.ecpay.com.tw/?p=2856)（官方）
