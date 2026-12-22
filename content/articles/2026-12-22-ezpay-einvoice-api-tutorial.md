---
title: ezPay 簡單付電子發票 API 串接教學：PostData_ AES 加密、開立發票、CheckCode 驗證與常見錯誤碼
short: ezPay 電子發票 API 串接教學
slug: ezpay-einvoice-api-tutorial
description: 藍新 ezPay 簡單付電子發票標準版 API（EZP_INVI_1.2.2）串接教學：測試環境與字軌設定、PostData_ AES-256-CBC 加密、/Api/invoice_issue B2B／B2C 參數差異、CheckCode 驗證與常見錯誤碼整理，附 Node.js 與 Python 範例。
date: 2026-12-22
updated: 2026-12-22
tags: ezPay, 藍新, 電子發票, API, AES, CheckCode
topics: einvoice, security, debug
draft: false
---

自架網站如果已經串了[藍新金流 MPG](/articles/newebpay-mpg-tutorial/)，電子發票通常會搭配同集團的 **ezPay 簡單付電子發票加值服務平台**。實作時最容易卡關的地方有四個：**POST 欄位名稱 `MerchantID_` 與 `PostData_` 結尾都有底線**、**AES-256-CBC 官方範例採 32 位元組區塊補齊（padding）**、**回應 JSON 裡的 `Result` 是一個 JSON 字串要再 parse 一次**，以及 **B2B 與 B2C 的商品單價／小計含稅規則相反**。

這篇依 ezPay 官方《電子發票技術串接手冊 標準版（EZP_INVI_1.2.2）》，整理從測試環境字軌設定、請求加密、開立發票參數、回應 `CheckCode` 驗證到常見錯誤代碼排解的完整步驟，並附上已用官方測試向量驗證過的 Node.js 與 Python 範例。

> [!WARNING]
> **版本與驗證範圍說明。** 本文對應 ezPay 標準版串接手冊 `EZP_INVI_1.2.2`（開立發票 `Version` 固定帶 `1.5`）。文中的 `PostData_` AES-256-CBC 加密與 `CheckCode` SHA256 驗證程式，已依手冊附件一、附件二的官方範例參數完成離線比對驗證，未向測試環境 `cinv.ezpay.com.tw` 送出實單；正式開立前請務必在自己的測試商店實際跑過完整流程。

## 一、整體串接流程與常用端點

ezPay 電子發票採用 **後端對後端（Server-to-Server）標準 HTTP Form POST**（UTF-8 編碼），外層只傳兩個欄位：`MerchantID_`（明文商店代號）與 `PostData_`（將業務參數轉為 query string 後以 AES-256-CBC 加密成的十六進位字串）。

標準版手冊提供七個主要 API 端點，測試環境網域為 `https://cinv.ezpay.com.tw`，正式環境為 `https://inv.ezpay.com.tw`：

| 功能 | 端點路徑 | 固定 `Version` | 說明 |
| --- | --- | --- | --- |
| 開立發票 | `POST /Api/invoice_issue` | `1.5` | 支援即時開立（`Status=1`）、等待觸發（`0`）、預約自動開立（`3`） |
| 觸發開立發票 | `POST /Api/invoice_touch_issue` | `1.0` | 針對待觸發或預約開立的暫存發票執行正式開立 |
| 作廢發票 | `POST /Api/invoice_invalid` | `1.0` | 須於開立發票上傳財政部完成後才可作廢 |
| 開立折讓 | `POST /Api/allowance_issue` | `1.3` | 開立電子發票折讓單 |
| 觸發折讓 | `POST /Api/allowance_touch_issue` | `1.0` | 確認或取消待觸發的折讓單 |
| 作廢折讓 | `POST /Api/allowanceInvalid` | `1.0` | 注意路徑為駝峰命名，與其他端點的底線風格不同 |
| 查詢發票 | `POST /Api/invoice_search` | `1.3` | 依發票號碼或自訂訂單編號查詢明細 |

## 二、測試與正式環境準備

與[綠界電子發票 API](/articles/ecpay-einvoice-api-tutorial/)提供公開通用測試帳號不同，ezPay 測試環境須自行申請測試商店，步驟如下：

1. **申請測試會員與商店**：前往測試平台 `https://cinv.ezpay.com.tw/` 申請會員並建立測試商店，待平台審核啟用後，取得該商店專屬的 `MerchantID`、`HashKey`（32 字元）與 `HashIV`（16 字元）。
2. **新增測試發票字軌（關鍵步驟）**：登入測試平台後，進入 **【管理設定／發票字軌號碼設定】** 新增測試發票字軌號碼。如果略過這一步，呼叫開立 API 會無法配號。
3. **查詢開立結果**：測試開立成功後，可在測試平台 **【銷項發票作業／銷項發票查詢】** 確認發票明細。
4. **切換正式環境**：正式平台為 `https://inv.ezpay.com.tw/`，同樣須先審核啟用、取得正式金鑰並於【管理設定／發票字軌號碼設定】設定電子發票專用字軌號碼。

> [!TIP]
> `HashKey` 與 `HashIV` 只應存在後端環境變數或密鑰管理服務中，切勿寫進前端程式碼或簽入 Git 版本庫。

## 三、`PostData_` AES-256-CBC 加密規則

送出請求時，HTTP Header 使用 `Content-Type: application/x-www-form-urlencoded`，Body 只有兩個參數（**注意結尾都有底線 `_`**）：

- `MerchantID_`：ezPay 電子發票商店代號（Varchar(15)）
- `PostData_`：加密後的十六進位小寫字串

`PostData_` 的產生步驟依手冊附件一如下：

1. 將業務參數整理成 key-value 並以 URL Query String 格式串接（相當於 PHP 的 `http_build_query`）。
2. 以 **32 位元組（blocksize = 32）** 做 PKCS#7 風格補齊：計算 `pad = 32 - (byteLength % 32)`，在明文尾端補上 `pad` 個值為 `pad` 的位元組。
3. 使用 `AES-256-CBC`（`HashKey` 為 32 位元組金鑰、`HashIV` 為 16 位元組初始向量），關閉演算法預設 padding（`OPENSSL_ZERO_PADDING` / `setAutoPadding(false)`），加密後轉成小寫十六進位字串。

> [!NOTE]
> 標準 AES 的區塊長度其實是 16 位元組，但 ezPay 手冊附件一的官方 PHP 範例明確以 `addpadding($string, $blocksize = 32)` 補齊後再關閉自動 padding 加密。若直接沿用程式庫預設的 16 位元組 PKCS#7 padding，與手冊附件一測試向量會有尾端差異，建議依官方 32 位元組實作以確保相容。

### Node.js 範例（已通過官方附件一測試向量驗證）

```js
import crypto from "node:crypto";

function addPadding(buf, blockSize = 32) {
  const pad = blockSize - (buf.length % blockSize);
  return Buffer.concat([buf, Buffer.alloc(pad, pad)]);
}

export function encryptPostData(params, hashKey, hashIV) {
  // URLSearchParams 採 application/x-www-form-urlencoded，與 PHP http_build_query 一致
  const query = new URLSearchParams(params).toString();
  const padded = addPadding(Buffer.from(query, "utf8"), 32);
  const cipher = crypto.createCipheriv("aes-256-cbc", hashKey, hashIV);
  cipher.setAutoPadding(false);
  return Buffer.concat([cipher.update(padded), cipher.final()]).toString("hex");
}

// 送出開立發票請求範例
export async function issueInvoice({ merchantId, hashKey, hashIV, params, isProd = false }) {
  const endpoint = isProd
    ? "https://inv.ezpay.com.tw/Api/invoice_issue"
    : "https://cinv.ezpay.com.tw/Api/invoice_issue";

  const body = new URLSearchParams({
    MerchantID_: merchantId,
    PostData_: encryptPostData(params, hashKey, hashIV),
  });

  const res = await fetch(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body,
  });
  return res.json();
}
```

### Python 範例（已通過官方附件一測試向量驗證）

```python
from urllib.parse import urlencode
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

def add_padding(data: bytes, block_size: int = 32) -> bytes:
    pad = block_size - (len(data) % block_size)
    return data + bytes([pad]) * pad

def encrypt_post_data(params: dict[str, str], hash_key: str, hash_iv: str) -> str:
    query = urlencode(params)
    padded = add_padding(query.encode("utf-8"), 32)
    cipher = Cipher(
        algorithms.AES(hash_key.encode("utf-8")),
        modes.CBC(hash_iv.encode("utf-8")),
    )
    encryptor = cipher.encryptor()
    return (encryptor.update(padded) + encryptor.finalize()).hex()
```

## 四、開立發票（`/Api/invoice_issue`）關鍵參數與 B2B／B2C 差異

`PostData_` 內含的核心參數如下（`Version` 固定帶 `1.5`；手冊附件一舊範例程式仍寫 `1.4`，若使用混合稅率會觸發 `INV10017`，實作請一律帶 `1.5`）：

| 參數名稱 | 必填 | 格式／範例 | 說明 |
| --- | --- | --- | --- |
| `RespondType` | 是 | `JSON` 或 `String` | 建議固定帶 `JSON` |
| `Version` | 是 | `1.5` | 固定帶 `1.5` |
| `TimeStamp` | 是 | Unix 時間戳記（秒） | 如 `1734850000` |
| `TransNum` | 否 | Varchar(20) | 有同時用 ezPay 金流時帶入交易序號，否則留空 |
| `MerchantOrderNo` | 是 | Varchar(20) | 商店自訂編號，限英、數字、`_`，同商店不可重複 |
| `Status` | 是 | `1` / `0` / `3` | `1` 即時開立；`0` 等待觸發；`3` 預約開立（須帶 `CreateStatusTime`，格式 `YYYY-MM-DD`） |
| `Category` | 是 | `B2B` / `B2C` | `B2B` 為營業人（三聯式）；`B2C` 為個人（二聯式） |
| `BuyerName` | 是 | Varchar(60 / 30) | B2B 限 60 字元（填買方營業人名稱，不足可帶統編）；B2C 限 30 字元（個人姓名或會員編號） |
| `BuyerUBN` | 條件 | 8 碼純數字 | `Category=B2B` 時必填；B2C 為選填 |
| `BuyerEmail` | 條件 | Varchar(50) | 寄送發票查詢資訊；`CarrierType=2`（ezPay 會員載具）時**必填** |
| `TaxType` | 是 | `1` / `2` / `3` / `9` | `1` 應稅；`2` 零稅率（須帶 `CustomsClearance`）；`3` 免稅；`9` 混合稅率（限 B2C） |
| `TaxRate` | 是 | Float | 一般應稅帶 `5`；零稅率與免稅帶 `0` |
| `Amt` / `TaxAmt` / `TotalAmt` | 是 | Int(10) | 銷售額（未稅）、稅額、發票總金額（含稅），系統檢核 `Amt + TaxAmt = TotalAmt` |
| `ItemName` / `ItemCount` / `ItemUnit` / `ItemPrice` / `ItemAmt` | 是 | 多筆以 `|` 分隔 | 系統檢核每筆 `ItemCount * ItemPrice = ItemAmt`；`ItemUnit` 限中文 2 字或英數 6 字 |
| `Comment` | 否 | Varchar(200) | 發票備註，字數限 200 字 |

### 最容易寫錯的 B2B 與 B2C 差異

| 項目 | `Category=B2B`（公司戶） | `Category=B2C`（個人戶） |
| --- | --- | --- |
| `BuyerUBN` | **必填**（8 碼統一編號） | 選填（通常留空） |
| `PrintFlag` | **必填 `Y`**（索取紙本） | 若 `CarrierType` 與 `LoveCode` 皆空則必填 `Y`；使用載具或捐贈時帶 `N` |
| `CarrierType` / `LoveCode` | 不適用（留空） | 兩者互斥：有載具時 `LoveCode` 必空，有捐贈碼時 `CarrierType` 必空 |
| `ItemPrice` 與 `ItemAmt` | **未稅金額** | **含稅金額** |

> [!WARNING]
> **金額計算檢核請先與公司財會確認。** 手冊註明平台僅檢核「`ItemAmt = ItemCount × ItemPrice`」與「`TotalAmt = Amt + TaxAmt`」兩項關係，未稅銷售額與稅額的四捨五入方式仍須依營業人自身會計規則計算。

### B2C 載具與捐贈參數規則

- **`CarrierType=0`（手機條碼）**：`CarrierNum` 第 1 碼為 `/` 加 7 碼大寫英數或 `+` `-` `.`（共 8 碼，不可含前後空白）。
- **`CarrierType=1`（自然人憑證條碼）**：`CarrierNum` 為 2 碼大寫英字加 14 碼數字。
- **`CarrierType=2`（ezPay 電子發票載具）**：不需事先向財政部申請，`CarrierNum` 由商店自訂可識別買受人的代號（如 Email、手機號碼或會員編號），`BuyerEmail` 為必填。若希望中獎時開放買受人至合作超商 Kiosk（手冊註明為全家 FamiPort）列印兌獎，可帶入 `KioskPrintFlag=1`。
- **`CarrierNum` 編碼**：手冊要求先對 `CarrierNum` 做 `rawurlencode`（在 JS 相當於 `encodeURIComponent`）再放進參數陣列，避免 `/` 或 `+` 在傳輸過程被過濾。
- **`LoveCode`（捐贈碼）**：限 3～7 碼純數字，有填時 `CarrierType` 必須為空值且 `PrintFlag=N`。

## 五、解析開立回應與驗證 `CheckCode`

當 `RespondType=JSON` 且開立成功時，ezPay 會回傳以下結構（節錄自手冊範例）：

```json
{
  "Status": "SUCCESS",
  "Message": "電子發票開立成功",
  "Result": "{\"CheckCode\":\"00E108DF...\",\"MerchantID\":\"3502275\",\"MerchantOrderNo\":\"201511031758110280\",\"InvoiceNumber\":\"DS12223139\",\"TotalAmt\":348,\"InvoiceTransNo\":\"15110317583641325\",\"RandomNum\":\"4253\",\"CreateTime\":\"2015-11-03 17:58:36\"}"
}
```

處理回應時要注意三個實務細節：

1. **`Result` 是 JSON 字串而非物件**：拿到外層 JSON 後，須先檢查 `Status === "SUCCESS"`，再對 `Result` 執行一次 `JSON.parse()`（Python 為 `json.loads()`）才能取出 `InvoiceNumber`、`InvoiceTransNo`、`RandomNum`、`CheckCode` 等欄位。只有 `Status=1`（即時開立）才會回傳 `InvoiceNumber`；`PrintFlag=Y` 時才會附帶 `BarCode`、`QRcodeL`、`QRcodeR`。
2. **重複送出的冪等行為**：依手冊說明，若送出的 `PostData_` 與已開立成功的那筆**完全一致**，平台仍會回傳 `Status=SUCCESS` 與原發票 `Result`；但若只重複了 `MerchantOrderNo` 而內容不同，就會回傳 `LIB10003`（商店自訂編號重複）。
3. **驗證 `CheckCode`（注意 `HashIV` 在前、`HashKey` 在後）**：從 `Result` 取出五個固定欄位——`InvoiceTransNo`、`MerchantID`、`MerchantOrderNo`、`RandomNum`、`TotalAmt`——依字母 A～Z 排序並以 `&` 串聯，**前面加上 `HashIV=<你的HashIV>&`，後面加上 `&HashKey=<你的HashKey>`**，再以 SHA256 雜湊並轉大寫，與回傳的 `CheckCode` 比對。

### Node.js `CheckCode` 驗證範例（已通過官方附件二測試向量驗證）

```js
import crypto from "node:crypto";

export function computeCheckCode(resultObj, hashKey, hashIV) {
  const keys = [
    "InvoiceTransNo",
    "MerchantID",
    "MerchantOrderNo",
    "RandomNum",
    "TotalAmt",
  ];
  const sortedQuery = keys
    .map((k) => `${k}=${encodeURIComponent(String(resultObj[k]))}`)
    .join("&");
  const raw = `HashIV=${hashIV}&${sortedQuery}&HashKey=${hashKey}`;
  return crypto.createHash("sha256").update(raw, "utf8").digest("hex").toUpperCase();
}
```

### Python `CheckCode` 驗證範例（已通過官方附件二測試向量驗證）

```python
import hashlib
from urllib.parse import urlencode

def compute_check_code(result_obj: dict, hash_key: str, hash_iv: str) -> str:
    keys = [
        "InvoiceTransNo",
        "MerchantID",
        "MerchantOrderNo",
        "RandomNum",
        "TotalAmt",
    ]
    sorted_query = urlencode([(k, str(result_obj[k])) for k in keys])
    raw = f"HashIV={hash_iv}&{sorted_query}&HashKey={hash_key}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest().upper()
```

## 六、常見錯誤代碼與除錯清單

以下整理手冊第九章在開發與維運階段最常遇到的錯誤代碼：

| 錯誤代碼 | 官方說明 | 常見排查方向 |
| --- | --- | --- |
| `KEY10002` | 資料解密錯誤 | 確認 `HashKey`／`HashIV` 是否混用測試與正式環境、是否用了 32 位元組 padding、以及加密輸出是否為十六進位字串 |
| `KEY10006` | 商店未申請啟用電子發票 | 檢查商店在測試或正式平台是否已完成審核啟用 |
| `KEY10010` / `KEY10011` | 商店代號空白／`PostData_` 欄位空白 | 檢查 POST 欄位名是否漏掉結尾底線 `_`（必須為 `MerchantID_` 與 `PostData_`） |
| `INV10003` / `INV10004` | 商品資訊格式錯誤／商品小計計算錯誤 | 確認多項商品以 `|` 分隔時各欄位數量一致，且每筆 `ItemCount × ItemPrice = ItemAmt` |
| `INV10012` | 發票金額、課稅別驗證錯誤 | 檢查 `Amt + TaxAmt = TotalAmt`、B2B 未稅／B2C 含稅設定是否寫反 |
| `INV10017` | 輸入的版本不支援混合稅率功能 | 將 `Version` 改為 `1.5`（不要複製舊範例的 `1.4`） |
| `LIB10003` | 商店自訂編號重複 | 同商店 `MerchantOrderNo` 不可重複；重試開立時確認訂單狀態，勿覆用已開立編號 |
| `LIB10007` / `LIB10008` | 無法作廢／超過可作廢期限 | 已執行過折讓的發票不可作廢；超過作廢期限須改走折讓流程 |
| `LIB10009` | 發票已開立，但未上傳至財政部，無法作廢 | 剛開立完成的發票須待平台完成上傳財政部後，才能呼叫 `/Api/invoice_invalid` |
| `INV90005` / `INV90006` | 未簽定合約或合約已到期／可開立張數已用罄 | 登入正式平台確認合約狀態與剩餘張數配額 |

## 參考資料

- [ezPay 簡單付電子發票加值服務平台 — 文件下載專區](https://inv.ezpay.com.tw/Invoice_index/download)
- [ezPay 電子發票技術串接手冊 標準版（EZP_INVI_1.2.2 PDF）](https://inv.ezpay.com.tw/dw_files/info_api/EZP_INVI_1_2_2.pdf)
- 站內延伸閱讀：[藍新金流 MPG 串接教學](/articles/newebpay-mpg-tutorial/)、[綠界電子發票 API 串接教學](/articles/ecpay-einvoice-api-tutorial/)
