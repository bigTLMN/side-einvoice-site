---
title: 藍新 ezPay 電子發票 B2C/B2B 開立、作廢與折讓 7 大踩坑實錄
slug: ezpay-einvoice-b2c-b2b-pitfalls
description: 整理藍新 ezPay 電子發票串接時，B2C／B2B 開立、作廢與折讓最常見的 7 大踩坑：Category 與 BuyerUBN、PrintFlag／載具／捐贈互斥、TaxType 與含稅未稅、跨期不可作廢、MerchantOrderNo 唯一、測試與正式環境混用，以及加密編碼與回傳解析。規格以官方最新文件為準。
date: 2026-12-23
updated: 2026-12-23
tags: ezPay 電子發票, 藍新電子發票, B2C B2B, 發票作廢, 發票折讓, MerchantOrderNo, PrintFlag, BuyerUBN
draft: false
---
藍新 ezPay 電子發票 API 不是把 JSON 直接 POST 出去。實務上會先組出開立、作廢或折讓所需欄位，再以商店的 HashKey、HashIV 加密後傳送；回傳同樣要先解密、再解析。欄位規則一旦和「買受人是誰、要不要紙本、金額是含稅還是未稅」對不上，發票就會被退件，後續作廢與折讓也會卡住。

本文依現場最常重現的 7 個坑整理：每個坑說明症狀、原因與正確做法，並附欄位範例或程式片段。欄位名稱、必填條件、金額公式、環境網址與版本號都可能調整，請一律以各服務商官方文件最新版本為準。若你還在打通第一張發票，可先對照本站的 ezPay 電子發票 API 教學。

## 踩坑 1：B2C 與 B2B 的 Category 搞混，B2B 沒帶 BuyerUBN

### 症狀

結帳頁明明讓顧客填了公司統編，開立卻失敗；或發票開出去了，但買受人資料像一般消費者，公司無法拿來扣抵。後台查詢時，Category 與買受人統編對不起來。

### 原因

ezPay 以 `Category` 區分買受人型態。常見寫法是 `B2C` 代表個人、`B2B` 代表營業人。兩種發票的買受人欄位規則不同：

| 情境 | Category | BuyerUBN（買受人統一編號） | 其他買受人欄位 |
| --- | --- | --- | --- |
| 一般消費者 | B2C | 通常不帶，或依文件允許留空 | 姓名、信箱等依需求 |
| 公司行號、需打統編 | B2B | 必填，且須符合統一編號格式 | 買受人名稱建議填公司登記名稱 |

最常見的錯誤是：前端已收集統編，後端仍固定送 `Category=B2C`；或送了 `B2B`，卻漏了 `BuyerUBN`。也有人把「發票抬頭」當成統編，或把賣方自己的統編填進買受人欄位。

### 正確做法

開立前先依結帳選擇決定類別，再組欄位。統編請做基本格式檢查，並與抬頭分開存放。細節以官方最新文件為準。

```json
{
  "Category": "B2B",
  "BuyerName": "範例股份有限公司",
  "BuyerUBN": "12345678",
  "BuyerEmail": "invoice@example.com",
  "PrintFlag": "Y"
}
```

B2C 範例則不應誤帶無效統編：

```json
{
  "Category": "B2C",
  "BuyerName": "王小明",
  "BuyerEmail": "buyer@example.com",
  "PrintFlag": "N",
  "CarrierType": "0",
  "CarrierNum": "/ABC1234"
}
```

## 踩坑 2：PrintFlag、CarrierType、LoveCode 互斥與必填沒對齊

### 症狀

B2C 開立被退，訊息大意是紙本、載具、捐贈條件衝突；或 B2B 發票 `PrintFlag` 不是 `Y`。有時發票開立成功，但顧客既拿不到載具歸戶，也沒有紙本可領。

### 原因

`PrintFlag`（是否索取紙本）、`CarrierType`／`CarrierNum`（載具）、`LoveCode`（捐贈碼）是一組互斥且連動的欄位。官方常見規則如下，實作時仍須對照最新文件：

| 條件 | PrintFlag | 載具 | 捐贈碼 |
| --- | --- | --- | --- |
| B2B | 必為 Y | 通常不使用 B2C 載具流程 | 不適用一般捐贈流程 |
| B2C，顧客要載具 | N | 必填對應載具類別與號碼 | 不可同時捐贈 |
| B2C，顧客要捐贈 | N | 不可同時帶載具 | 必填合法捐贈碼 |
| B2C，無載具、無捐贈 | 須索取紙本（Y） | 空白 | 空白 |

踩坑點包括：載具和捐贈同時送出；有載具卻仍 `PrintFlag=Y`；B2C 什麼都沒選卻 `PrintFlag=N`；手機條碼格式未驗證；把賣場會員卡號當成載具號碼。載具類別代碼與號碼規則以官方文件為準。

### 正確做法

結帳頁用單一選擇題：「載具／捐贈／紙本」，不要三個核取方塊各自為政。後端依選擇只填一組欄位。

```php
<?php
// 示意：B2C 依結帳選擇組互斥欄位。實際程式碼與格式以官方文件為準。
if ($choice === 'carrier') {
    $payload['PrintFlag'] = 'N';
    $payload['CarrierType'] = $carrierType; // 例如手機條碼
    $payload['CarrierNum'] = $carrierNum;
    $payload['LoveCode'] = '';
} elseif ($choice === 'donate') {
    $payload['PrintFlag'] = 'N';
    $payload['CarrierType'] = '';
    $payload['CarrierNum'] = '';
    $payload['LoveCode'] = $loveCode;
} else {
    // B2C 無載具、無捐贈：索取紙本
    $payload['PrintFlag'] = 'Y';
    $payload['CarrierType'] = '';
    $payload['CarrierNum'] = '';
    $payload['LoveCode'] = '';
}

if ($payload['Category'] === 'B2B') {
    $payload['PrintFlag'] = 'Y';
}
```

## 踩坑 3：TaxType 與含稅／未稅算錯，明細加總對不上總額

### 症狀

開立被退，原因與銷售額、稅額、總計或明細加總不符有關。B2C 看起來只差一元；B2B 則是公司拿到的銷售額、稅額和採購單對不上。

### 原因

`TaxType` 表示課稅別，應稅、零稅率、免稅、混合稅率等代碼與適用條件以官方文件為準。金額欄位通常包含銷售額、稅額、總計，以及品名、數量、單價、小計等明細。關鍵差異在於：

- **B2C**：對顧客多半是含稅價。明細與總額常以含稅為基礎，再拆出銷售額與稅額。
- **B2B**：需能區分銷售額與稅額，方便營業人入帳。明細單價、小計的含稅或未稅定義，必須依官方對 B2B 的說明處理。
- 不論哪一種，**明細加總必須等於對應總額**，四捨五入規則也要全站一致，不可有的品項先稅後加、有的先加後稅。

常見錯誤：把金流實收含稅金額直接填進 B2B 未稅欄；運費、折扣沒進明細；多品項用 `|` 串接時筆數不一致；`TaxType` 非應稅卻仍用一般稅率去拆稅。稅率與公式以官方最新公告為準，本文不列固定稅率數字當唯一依據。

### 正確做法

先固定「商店標價是含稅還是未稅」，再寫一層金額轉換，開立前做加總檢查。

```javascript
// 示意：開立前檢查明細小計加總是否等於銷售相關總額
function assertItemsMatch(itemAmts, expectedTotal) {
  const sum = itemAmts.reduce((acc, n) => acc + n, 0);
  if (sum !== expectedTotal) {
    throw new Error("明細加總與總額不符，請先修正再送出開立");
  }
}

// B2C 常見思路：顧客支付含稅總額 totalWithTax
// 銷售額與稅額的拆法、四捨五入，以 ezPay 官方文件為準
// B2B 常見思路：先得到未稅銷售額，再計算稅額與含稅總計
```

混合稅率、零稅率出口、免稅商品不要套用同一套應稅公式。不確定的欄位請對照官方文件後再上線。

## 踩坑 4：跨期仍想作廢，或已折讓又直接作廢

### 症狀

財務要取消整張發票，系統重送作廢卻失敗；或發票已經部分退貨開過折讓，再送作廢仍被拒絕。帳上出現「作廢失敗、折讓也沒開」的空窗。

### 原因

作廢與折讓的適用時機不同：

| 狀況 | 較合理的處理方向 | 注意 |
| --- | --- | --- |
| 發票仍可作廢的期間，且交易整筆取消 | 走作廢 | 期限與申報狀態以官方及稅務規定為準 |
| 已跨期，或該期已申報 | 不可作廢，改開折讓 | 不要捏造固定天數，以官方與會計師說明為準 |
| 發票已有折讓紀錄 | 不可直接作廢原發票 | 需先釐清折讓狀態與後續文件 |
| 部分退貨、部分退款 | 通常開折讓，而非作廢整張 | 折讓金額與品項要對得上原發票 |

技術上常見兩個 API 流程：作廢與折讓。已折讓的發票不能當成從未調整過的發票直接作廢。跨期後若仍呼叫作廢，只會得到失敗，顧客退款流程也會中斷。

### 正確做法

在系統內為每張發票保存狀態：已開立、已作廢、已折讓、折讓金額累計。退款時先判斷「整筆取消且仍可作廢」或「只能折讓」。跨期與申報時點請與會計流程對齊，不要只看工程日曆天數。作廢、折讓的可執行條件以官方最新文件為準。

```text
退款請求
  ├─ 原發票已折讓？ → 不可直接作廢，改走折讓相關流程並人工覆核
  ├─ 仍符合可作廢條件，且整筆取消？ → 呼叫作廢
  └─ 已跨期、已申報，或部分退貨？ → 開立折讓，並保存折讓單號
```

## 踩坑 5：MerchantOrderNo 不唯一，重送就被退件

### 症狀

同一筆訂單因逾時重試，第二次開立失敗；或不同訂單誤用同一個商店自訂編號。日誌裡看得到「編號重複」一類訊息，但顧客其實只付一次款。

### 原因

`MerchantOrderNo` 是商店自訂編號，在同一商店範圍內必須唯一。ezPay 以此辨識是否為同一張開立請求。重送相同編號，即使其他欄位已修正，仍可能被退件。有人用「日期＋流水號」但多台應用伺服器各自計數，或用金流交易號卻在付款失敗重刷後重複使用。

### 正確做法

以資料庫唯一約束保存 `MerchantOrderNo`，開立前先寫入、成功後回寫發票號碼。重試時先查詢原編號狀態，確認未開立再決定是否重送；不要每次重試都產生新編號，否則可能重複開立。編號長度、允許字元以官方文件為準。

```sql
-- 示意：以唯一鍵避免同一商店重複使用自訂編號
CREATE TABLE invoice_issue_log (
  merchant_order_no VARCHAR(64) NOT NULL,
  order_id VARCHAR(64) NOT NULL,
  status VARCHAR(32) NOT NULL,
  invoice_number VARCHAR(32) NULL,
  PRIMARY KEY (merchant_order_no)
);
```

這也是冪等性的核心：同一筆業務訂單對應穩定的商店自訂編號，而不是每次 HTTP 重試都換號或撞號。

## 踩坑 6：測試環境與正式環境的網址、商店代號、HashKey／HashIV 混用

### 症狀

測試環境明明開立成功，一切到正式就解密失敗、商店驗證失敗，或打到錯誤主機。也有人正式金鑰配上測試網址，得到難以解讀的錯誤。

### 原因

ezPay 測試與正式環境的 API 網址、商店代號、HashKey、HashIV 是分開的。加密金鑰只要有一邊不對，密文就無法正確還原。常見混用包括：環境變數只改了網址沒改金鑰、把金流商店的 HashKey 拿來發票使用、本機 `.env` 與正式機設定不一致。

### 正確做法

用同一組設定物件綁定「環境名稱、API 網址、商店代號、HashKey、HashIV」，禁止交叉組裝。金鑰只放伺服器端，不要寫進前端或版本庫。網址與後台申請資訊以官方最新文件為準。

```php
<?php
$env = getenv('EZPAY_INVOICE_ENV'); // test 或 production
$config = [
    'test' => [
        'url' => getenv('EZPAY_INVOICE_TEST_URL'),
        'merchant_id' => getenv('EZPAY_INVOICE_TEST_MERCHANT_ID'),
        'hash_key' => getenv('EZPAY_INVOICE_TEST_HASH_KEY'),
        'hash_iv' => getenv('EZPAY_INVOICE_TEST_HASH_IV'),
    ],
    'production' => [
        'url' => getenv('EZPAY_INVOICE_PROD_URL'),
        'merchant_id' => getenv('EZPAY_INVOICE_PROD_MERCHANT_ID'),
        'hash_key' => getenv('EZPAY_INVOICE_PROD_HASH_KEY'),
        'hash_iv' => getenv('EZPAY_INVOICE_PROD_HASH_IV'),
    ],
];
$current = $config[$env];
```

上線前用一筆測試商店發票確認：加密、解密、回傳解析都在「同一環境」完成。

## 踩坑 7：加密前編碼、回傳解析、時間戳記或版本號錯誤

### 症狀

明文欄位看起來都對，API 仍失敗；或 HTTP 有回應，程式卻讀不到發票號碼。有時偶發失敗，重試又成功。

### 原因

ezPay 電子發票以加密資料傳送，錯誤常出在「加密前」與「解密後」，不一定是業務欄位本身：

- 加密前字串的編碼、參數串接順序或 URL Encode 處理與文件不一致，中文品名特別容易出事。
- HashKey、HashIV 長度或內容含空白、換行。
- 回傳先當 JSON 解析，其實外層仍是加密字串；或解密後才是查詢結果。
- 時間戳記單位、時區或過期判斷與官方要求不符。
- API 版本號未依目前文件填寫，舊範例程式仍在使用。

這些細節以各服務商官方文件最新版本為準。本站不列出特定錯誤代碼編號，避免與現行文件不一致。可用 [JSON 格式化工具](/tools/json-formatter/) 檢查解密後內容，用 [URL Encode／Decode 工具](/tools/url-encode-decode/) 核對編碼，金流回呼則可用 [Webhook Payload 檢視器](/tools/webhook-inspector/) 分開查，不要和發票密文混在同一支解析器。

### 正確做法

把流程固定成：組明文 → 依文件編碼 → 加密 → 送出 → 解密 → 解析 → 驗證狀態。時間戳記在送出當下產生。版本號做成設定，而不是散落在各函式。

```javascript
// 示意：先解密再解析，不要假設 HTTP body 已是發票 JSON
async function parseEzpayInvoiceResponse(rawBody, hashKey, hashIv) {
  const decrypted = decryptAes(rawBody, hashKey, hashIv); // 演算法與填充以官方文件為準
  const data = JSON.parse(decrypted);
  return data;
}
```

若解密失敗，先查環境金鑰與編碼，再查業務欄位。需要對錯誤訊息做分類時，可搭配 [API 錯誤代碼查詢](/tools/api-error-codes/)，但仍以官方回傳原文與最新文件為準。

## 實務排錯清單

上線或客服回報「發票開不出來」時，建議依序核對：

1. 確認目前打的是測試或正式網址，且商店代號、HashKey、HashIV 屬於同一環境。
2. 解密回傳，保存原始明文，不要只記 HTTP 狀態碼。
3. 核對 `MerchantOrderNo` 是否唯一、是否為重送撞號。
4. 核對 `Category`：B2B 是否有合法 `BuyerUBN`，B2C 是否誤帶統編流程。
5. 核對 `PrintFlag`、載具、捐贈是否互斥；B2B 的 `PrintFlag` 是否為 Y；B2C 無載具無捐贈是否已索取紙本。
6. 核對 `TaxType`、含稅或未稅定義、明細加總與總額、四捨五入。
7. 作廢前確認是否跨期、是否已申報、是否已有折讓；不行就改折讓。
8. 核對時間戳記、版本號、加密前編碼與中文品名。
9. 對照 ezPay 電子發票 API 教學 與官方最新文件，確認欄位沒有沿用過期範例。
10. 自架站若同時處理金流與發票，可參考 [自架站電子發票導覽](/articles/self-hosted-site-einvoice-guide/)，把付款成功與開立發票的狀態機拆開。

## 下一步：讓發票串接更省時間

欄位規則對過一輪之後，最耗時的往往是反覆確認密文、JSON 與錯誤訊息。可先使用 [免費開發者工具](/tools/) 做格式與內容檢查，把問題留在測試環境。若希望少寫重複的加解密與開立流程，可詢問 Starter Kit 套件是否符合你的系統，請至 [串接服務](/services/) 說明現況。若 B2C／B2B、作廢折讓或既有訂單狀態需要客製，也可直接透過 [客製串接服務](/services/) 依需求評估。

本站文章僅供技術參考，不構成法律或稅務意見。
