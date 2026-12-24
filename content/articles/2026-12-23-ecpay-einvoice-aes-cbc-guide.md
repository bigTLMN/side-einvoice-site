---
title: 綠界電子發票 AES-128-CBC 加解密與常見退件錯誤排錯指南
slug: ecpay-einvoice-aes-cbc-guide
description: 說明綠界 B2C 電子發票 AES-128-CBC 加解密流程、HashKey／HashIV 保管、URL encode 注意事項，以及解密失敗、TimeStamp 逾時、RelateNumber 重複等常見退件排錯。
date: 2026-12-23
updated: 2026-12-23
tags: 綠界電子發票, AES-128-CBC, HashKey, HashIV, 電子發票串接, URL encode, B2C發票
draft: false
---
綠界 B2C 電子發票 API 把真正的業務欄位放在加密後的 `Data` 裡。外層看得到 `MerchantID`、時間戳記與一串密文，看不到開立內容。串接一開始若加解密順序、編碼或金鑰搞錯，常見結果是無法解密、padding 錯誤，或請求被退件卻對不到原因。

這篇依綠界 B2C 電子發票常見加密流程整理：先把業務欄位組成 JSON，再依綠界規定做 URL encode，接著用 `HashKey`／`HashIV` 做 AES-128-CBC、PKCS7 填充，最後 Base64 後放入外層請求。回應解密是反向流程。欄位名稱、編碼轉換、時效與格式限制可能調整，**一律以綠界官方文件最新版本為準**。

## 請求長什麼樣子

B2C 電子發票請求通常分成外層與內層。外層負責識別特店、時間與密文；內層才是開立、查詢、作廢、折讓等業務資料。

| 層級 | 常見欄位 | 角色 |
| --- | --- | --- |
| 外層 | `MerchantID` | 特店編號 |
| 外層 | `RqHeader` 內的 `TimeStamp` | 請求時間戳記 |
| 外層 | `Data` | 加密並 Base64 後的業務內容 |
| 內層（解密後） | 例如 `RelateNumber`、買受人、商品明細、金額、載具等 | 實際發票業務欄位 |

外層 JSON 示意（欄位名稱與型別請對照官方文件）：

```json
{
  "MerchantID": "2000132",
  "RqHeader": {
    "TimeStamp": 1730000000
  },
  "Data": "（此處為 Base64 密文）"
}
```

`MerchantID` 在示意中僅作格式參考，實際測試與正式特店編號請使用綠界提供的帳號。`TimeStamp` 的單位、允許誤差與逾時規則以官方最新公告為準。

## 加密流程：從 JSON 到 Data

加密順序錯一步，綠界端就無法還原原文。建議把流程固定成同一條管線，並用測試資料對過一次再上線。

### 1. 把業務欄位組成 JSON

先組出內層物件，再序列化成 JSON 字串。注意：

- 編碼建議使用 UTF-8，與官方文件一致。
- 不要把外層的 `MerchantID`、`RqHeader` 混進內層 `Data`。
- 金額、稅額、商品列數等欄位格式以官方文件為準；不要自行發明欄位名稱。
- JSON 的空白與換行通常不影響解密，但部分欄位若夾帶未跳脫字元，會讓後續 URL encode 結果改變。

開立示意（僅示範結構，必填欄位以官方文件為準）：

```json
{
  "MerchantID": "2000132",
  "RelateNumber": "DEMO202412240001",
  "CustomerName": "王小明",
  "SalesAmount": 100,
  "Items": [
    {
      "ItemName": "測試商品",
      "ItemCount": 1,
      "ItemWord": "件",
      "ItemPrice": 100,
      "ItemAmount": 100
    }
  ]
}
```

實際開立還可能包含列印、捐贈、載具、統一編號等欄位。缺漏或互斥組合要以官方規格判斷，不要只靠這段示意。

### 2. 依綠界規定做 URL encode

綠界規格要求在 AES 之前，先對 JSON 字串做 URL encode。這一步最常出問題，因為各語言函式的預設行為不一致：

- 有的函式把空白編成 `+`，有的編成 `%20`。
- 百分比編碼的十六進位可能是大寫或小寫。
- 部分字元在「標準 URL encode」與「綠界規定的編碼轉換規則」下結果不同。

**請以綠界官方文件與官方範例的編碼轉換規則為準。** 不要假設 PHP `urlencode`、Python `quote`／`quote_plus`、Node.js `encodeURIComponent` 的輸出可以直接拿去加密。實務上應先做出「綠界規格的 encode 字串」，再送進 AES；解密後也要依同一套規則做 URL decode。

若 encode 結果與綠界範例差一個字元，後續密文一定對不上。可用 [URL Encode／Decode 工具](/tools/url-encode-decode/) 先看編碼結果，再用 [綠界電子發票 AES 加解密工具](/tools/ecpay-invoice-aes/) 確認密文。

### 3. AES-128-CBC 與 PKCS7 填充

綠界 B2C 電子發票常見做法是：

- 演算法：AES
- 金鑰長度：128 bit（對應 AES-128）
- 模式：CBC
- 填充：PKCS7
- 金鑰：`HashKey`
- 初始向量：`HashIV`

AES 區塊大小是 16 bytes。PKCS7 會把明文補到 16 的倍數；若明文長度剛好是 16 的倍數，仍會再補一整塊。解密時若金鑰、IV、模式或填充不一致，就會出現 padding 錯誤。

`HashKey` 與 `HashIV` 必須以官方規定的位元組長度使用。長度不足、過長、前後空白、或把正式金鑰誤貼到測試環境，都會讓加解密失敗。實際長度與字元規則以官方文件為準。

### 4. Base64 後放入外層 `Data`

AES 產出的是二進位密文，不能直接塞進 JSON。需再做 Base64，得到可放進 `Data` 的文字。常見錯誤包括：

- Base64 過程把 `+`、`/`、`=` 弄丟或被 URL 傳輸改寫。
- 多做一次 Base64，或在 AES 前就對密文做 Base64。
- 複製密文時夾了換行或空白。

完整加密順序可記成：

**內層 JSON → 綠界規定的 URL encode → AES-128-CBC（PKCS7，`HashKey`／`HashIV`）→ Base64 → 外層 `Data`**

## 回應解密：反向走回去

收到回應後，外層同樣可能有 `Data` 密文。解密順序與加密相反：

1. 取出回應中的 `Data`。
2. Base64 解碼，得到二進位密文。
3. 以同一組環境的 `HashKey`／`HashIV` 做 AES-128-CBC 解密，並去除 PKCS7 填充。
4. 依綠界規定做 URL decode。
5. 解析 JSON，讀取業務結果與訊息。

若第 2 步就失敗，多半是 Base64 或傳輸過程被改寫。若第 3 步 padding 失敗，多半是金鑰、IV 或環境搞錯。若第 4、5 步失敗，要回頭檢查 URL encode／decode 是否與綠界規格一致。

回應外層是否另有狀態欄位、訊息欄位，以及成功／失敗時 `Data` 是否一定存在，都以官方文件為準。不要在還沒解密 `Data` 前，就把整包回應當成最終業務結果。

## HashKey、HashIV 的長度與保管

`HashKey` 與 `HashIV` 是電子發票加解密的核心秘密，等同於能讀寫該特店發票資料的能力。建議：

- 放在環境變數或金鑰管理服務，不要寫進程式碼倉庫、前端、行動 App 或日誌。
- 測試環境與正式環境使用**不同組**金鑰。切換環境時，特店編號、API 網址、`HashKey`、`HashIV` 要整組一起換，不要只換網址。
- 確認字串沒有多餘空白、換行或被試算表自動格式化。
- 正式金鑰若外洩，應依綠界後台與官方流程處理更換；本文不提供更換步驟細節，請以官方最新公告為準。

程式範例只使用測試用假值或環境變數。假值無法呼叫正式服務，也不能拿來對真實特店資料。

## Python 加解密範例

以下使用 `cryptography`，金鑰從環境變數讀取。URL encode 此處只做示範骨架；**實際上線前請改成綠界官方規定的編碼轉換**，並用官方範例核對。

安裝：

```bash
pip install cryptography
```

```python
import base64
import json
import os
from urllib.parse import quote, unquote

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

# 測試用假值；正式環境請改由環境變數注入真實金鑰
HASH_KEY = os.environ.get("ECPAY_INVOICE_HASH_KEY", "1234567890abcdef").encode("utf-8")
HASH_IV = os.environ.get("ECPAY_INVOICE_HASH_IV", "abcdef1234567890").encode("utf-8")


def ecpay_url_encode(raw: str) -> str:
    """
    骨架函式：請依綠界官方文件補上編碼轉換規則。
    不要假設 quote / quote_plus 的預設結果等於綠界規格。
    """
    encoded = quote(raw, safe="")
    # TODO: 依官方文件做大小寫、空白與特殊字元轉換
    return encoded


def ecpay_url_decode(raw: str) -> str:
    return unquote(raw)


def aes_encrypt(plain_text: str) -> str:
    padder = padding.PKCS7(128).padder()
    padded = padder.update(plain_text.encode("utf-8")) + padder.finalize()
    encryptor = Cipher(algorithms.AES(HASH_KEY), modes.CBC(HASH_IV)).encryptor()
    encrypted = encryptor.update(padded) + encryptor.finalize()
    return base64.b64encode(encrypted).decode("utf-8")


def aes_decrypt(cipher_b64: str) -> str:
    encrypted = base64.b64decode(cipher_b64)
    decryptor = Cipher(algorithms.AES(HASH_KEY), modes.CBC(HASH_IV)).decryptor()
    padded = decryptor.update(encrypted) + decryptor.finalize()
    unpadder = padding.PKCS7(128).unpadder()
    plain = unpadder.update(padded) + unpadder.finalize()
    return plain.decode("utf-8")


def encrypt_invoice_data(payload: dict) -> str:
    json_text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    url_encoded = ecpay_url_encode(json_text)
    return aes_encrypt(url_encoded)


def decrypt_invoice_data(data_field: str) -> dict:
    url_encoded = aes_decrypt(data_field)
    json_text = ecpay_url_decode(url_encoded)
    return json.loads(json_text)


if __name__ == "__main__":
    sample = {
        "MerchantID": "2000132",
        "RelateNumber": "DEMO202412240001",
        "SalesAmount": 100,
    }
    data_field = encrypt_invoice_data(sample)
    print(data_field)
    print(decrypt_invoice_data(data_field))
```

若改用 `pycryptodome`，AES-128-CBC 與 PKCS7 的觀念相同，差別只在 API。仍請把 `HashKey`、`HashIV` 轉成 16 bytes 後再建立 cipher，填充與去填充不要省略。

## Node.js 加解密範例

Node.js 使用內建 `crypto` 即可。`aes-128-cbc` 預設會做 PKCS 類填充，仍請確認金鑰與 IV 長度符合 AES-128-CBC 要求。

```javascript
const crypto = require("crypto");

const hashKey = Buffer.from(
  process.env.ECPAY_INVOICE_HASH_KEY || "1234567890abcdef",
  "utf8"
);
const hashIv = Buffer.from(
  process.env.ECPAY_INVOICE_HASH_IV || "abcdef1234567890",
  "utf8"
);

function ecpayUrlEncode(raw) {
  // 骨架：請依綠界官方文件補上編碼轉換，不要直接假設 encodeURIComponent 等於官方結果
  let encoded = encodeURIComponent(raw);
  // TODO: 依官方文件處理大小寫、空白與特殊字元
  return encoded;
}

function ecpayUrlDecode(raw) {
  return decodeURIComponent(raw);
}

function aesEncrypt(plainText) {
  const cipher = crypto.createCipheriv("aes-128-cbc", hashKey, hashIv);
  const encrypted = Buffer.concat([
    cipher.update(plainText, "utf8"),
    cipher.final(),
  ]);
  return encrypted.toString("base64");
}

function aesDecrypt(cipherB64) {
  const decipher = crypto.createDecipheriv("aes-128-cbc", hashKey, hashIv);
  const decrypted = Buffer.concat([
    decipher.update(Buffer.from(cipherB64, "base64")),
    decipher.final(),
  ]);
  return decrypted.toString("utf8");
}

function encryptInvoiceData(payload) {
  const jsonText = JSON.stringify(payload);
  return aesEncrypt(ecpayUrlEncode(jsonText));
}

function decryptInvoiceData(dataField) {
  const jsonText = ecpayUrlDecode(aesDecrypt(dataField));
  return JSON.parse(jsonText);
}

const sample = {
  MerchantID: "2000132",
  RelateNumber: "DEMO202412240001",
  SalesAmount: 100,
};

const dataField = encryptInvoiceData(sample);
console.log(dataField);
console.log(decryptInvoiceData(dataField));
```

兩邊都應先在本機做「加密後再解密，還原成原 JSON」的閉環測試。閉環成功只代表自己的加解密對稱，不代表 URL encode 已符合綠界規格；還要與官方範例或線上工具比對密文。

## 建議的驗證順序

自己寫的函式很容易「能跑但不符合規格」。建議固定用同一組測試 JSON：

1. 用 [JSON 格式化工具](/tools/json-formatter/) 確認內層內容沒有語法錯誤。
2. 用 [URL Encode／Decode 工具](/tools/url-encode-decode/) 觀察編碼前後差異。
3. 用 [綠界電子發票 AES 加解密工具](/tools/ecpay-invoice-aes/) 產生或還原 `Data`，與自己程式的輸出比對。
4. 用 [綠界電子發票 API 封包產生器](/tools/ecpay-invoice-request/) 組出完整外層請求，確認 `MerchantID`、`TimeStamp`、`Data` 位置正確。
5. 若收到看不懂的錯誤訊息，可先到 [API 錯誤代碼查詢](/tools/api-error-codes/) 對照，再回頭查官方文件。錯誤代碼編號與文案以各服務商官方文件最新版本為準。

比對時請使用同一環境的測試金鑰與同一段 JSON。金鑰不同、JSON 空白不同、encode 規則不同，密文都會不同，這是正常現象。

## 實務排錯清單

下面依症狀排列。先排除加解密與傳輸，再查業務欄位，比較不會在 RelateNumber 或金額上繞圈。

### 解密失敗或 padding 錯誤

- 測試金鑰是否用到正式環境，或正式金鑰是否用到測試環境。
- `HashKey` 與 `HashIV` 是否對調、是否含空白或換行。
- 是否誤用 AES-256、ECB，或漏做 PKCS7。
- 回應 `Data` 是否被截斷、被 HTML 跳脫，或 Content-Type 解析錯誤。
- 本機函式能否解開「自己剛加密的密文」。若連自己的密文都解不開，先修程式，不要先懷疑綠界。

### Base64 錯誤

- 密文長度是否明顯過短，或含非法字元。
- `+`、`/`、`=` 是否在傳遞或記錄過程被改成空白或其他符號。
- 是否把 URL encode 後的 JSON 誤當成 Base64 密文。
- 是否對同一段資料做了兩次 Base64。

### URL encode 大小寫、未編碼或重複編碼

- 加密前是否完全沒做 URL encode。
- 解密後是否忘記 URL decode，直接 `json.loads`。
- 百分比編碼大小寫是否與官方範例不一致。
- 空白是 `+` 還是 `%20`。
- 中文、括號、斜線等字元的轉換是否符合綠界規格。
- 是否 encode 了兩次，導致解密後仍看到 `%7B` 這類片段。

### TimeStamp 逾時

- 伺服器時間是否明顯快或慢。建議與可靠時間來源對時。
- 是否誤用毫秒卻傳了秒，或相反。單位以官方文件為準。
- 請求是否在佇列裡放太久才送出。逾時後應重新取時間戳記再送，不要重送舊封包裡的舊時間。
- 是否把時間戳記放錯層級，例如沒放進 `RqHeader`。

### RelateNumber 重複或格式錯誤

`RelateNumber` 是特店自訂編號，用來對應自家訂單與發票作業，也常被拿來做冪等性控制。常見問題：

- 重送同一張訂單時沿用已成功開立過的編號，被判定重複。
- 編號含有官方不允許的字元，或長度不符。
- 測試時每次都用同一個固定字串，第二次就失敗。
- 失敗重試時沒有先查詢該編號是否已開立成功，造成重複送件。

格式、長度與重複判定規則以官方文件為準。設計上應讓每一筆業務文件有穩定且可追蹤的編號，並在逾時或不確定結果時先查詢再決定是否重送。

### 欄位缺漏或組合不正確

加解密成功不代表發票一定開立成功。解密後若業務被退件，請檢查：

- 必填欄位是否缺少，例如特店識別、自訂編號、金額、商品明細。
- 載具、捐贈、統一編號、列印註記是否出現互斥組合。
- 金額、數量、稅額加總是否與明細不一致。
- 買受人名稱、Email、地址等欄位在特定開立條件下是否必填。
- 作廢、折讓是否引用了正確的原發票資訊。

欄位是否必填會隨開立型態改變，請對照官方最新文件，不要只抄舊範例。

### 建議排查順序

| 順序 | 檢查項目 | 通過標準 |
| --- | --- | --- |
| 1 | 環境與金鑰 | 測試／正式的網址、`MerchantID`、`HashKey`、`HashIV` 成套 |
| 2 | 本機閉環 | 自己加密的 `Data` 能自己解密回原 JSON |
| 3 | 官方規格編碼 | URL encode／decode 結果與官方範例一致 |
| 4 | 線上工具比對 | AES 工具與封包產生器輸出可對上 |
| 5 | 外層請求 | `MerchantID`、`RqHeader.TimeStamp`、`Data` 齊全且型別正確 |
| 6 | 業務欄位 | RelateNumber、金額、載具、統編、商品明細符合規格 |
| 7 | 重試策略 | 逾時或不確定時先查詢，避免重複開立 |

若卡在第 2 到第 4 步，問題幾乎都在加解密與編碼。若第 2 到第 5 步都過了，才把力氣放到業務欄位與官方錯誤訊息。

## 串接時容易忽略的細節

加密管線一旦寫死，後續開立、查詢、作廢、折讓通常都能共用同一套加解密。比較值得一次做對的是：

- 加解密模組集中管理，避免每個 API 各自實作一套 encode。
- 日誌只記 `RelateNumber`、外層狀態與必要追蹤資訊，不要把 `HashKey`、`HashIV` 或完整解密後個資寫進日誌。
- 正式上線前，用測試環境把開立成功、欄位錯誤、TimeStamp 過期、重複編號都走一遍。
- 官方文件改版時，先核對加密說明與範例，再改線上程式。費率、方案、規格與期限都以官方最新公告為準。

若你正在從零串接綠界電子發票，也可先看 [綠界電子發票 API 串接教學](/articles/ecpay-einvoice-api-tutorial/)，把整體流程與本文的加解密細節一起對過。

## 下一步：讓發票串接更省時間

加解密與退件排查最耗時的，通常不是寫第一版程式，而是反覆確認「這串密文到底對不對」。你可以先用 [免費開發者工具](/tools/) 裡的 [綠界電子發票 AES 加解密工具](/tools/ecpay-invoice-aes/) 與 [綠界電子發票 API 封包產生器](/tools/ecpay-invoice-request/) 對過同一組測試資料，再決定要不要改自己的實作。

若希望直接把加解密、封包組裝與常見流程收斂成可維護的專案骨架，可詢問 **Starter Kit 套件**。網站目前沒有 Starter Kit 專屬頁面，請到 [串接服務](/services/) 說明環境與需求。

若系統還要接既有訂單、載具、作廢折讓或對帳流程，也可透過 [串接服務](/services/) 洽詢客製串接與後續維護，依需求報價。

本站文章僅供技術參考，不構成法律或稅務意見。
