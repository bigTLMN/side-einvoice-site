---
title: 綠界電子發票 API 串接完整教學：開立、作廢、折讓（附 Node.js 範例）
slug: ecpay-einvoice-api-tutorial
description: 綠界 B2C 電子發票 API 的串接流程整理：測試環境資訊、AES 加密封包格式、開立／作廢／折讓的欄位，以及「已折讓的發票不能直接作廢」等實測結果。
date: 2026-12-16
updated: 2026-12-16
tags: 綠界, 電子發票, API
---

自架網站要開電子發票，最常見的選擇之一是綠界（ECPay）的 B2C 電子發票 API。這篇整理從測試環境到開立、作廢、折讓的完整流程，並附上可以直接改寫的 Node.js 範例。

文中的流程我們在 2026 年 12 月 16 日用綠界公開的測試特店實際跑過一次（開立 → 折讓 → 作廢），結果記錄在文末。

## 一、先準備測試環境資訊

綠界在官方 WooCommerce 外掛頁面公開了 B2C 電子發票的測試串接參數：

| 項目 | 值 |
| --- | --- |
| 特店編號（MerchantID） | 2000132 |
| HashKey | ejCk326UnaZWKisg |
| HashIV | q9jcZX8Ib9LM8wYk |

API 主機：

- 測試環境：`https://einvoice-stage.ecpay.com.tw`
- 正式環境：`https://einvoice.ecpay.com.tw`

> 測試參數是公開共用的，只能用在測試環境。正式環境的 HashKey、HashIV 要放在伺服器端（例如環境變數），不要寫進前端程式或版本控制。

## 二、封包格式：外層 JSON + 加密的 Data

綠界 B2C 電子發票 API 是用 JSON 傳送，每支 API 的外層格式都一樣：

```json
{
  "MerchantID": "2000132",
  "RqHeader": { "Timestamp": 1797353254 },
  "Data": "（加密後的字串）"
}
```

- `Timestamp` 是 Unix 時間（秒）。主機時間要校正，時間差太大會被拒絕。
- 官方文件在 `RqHeader` 另列有 `Revision` 欄位，請依你參考的官方文件版本填寫。
- `Data` 是把業務資料加密後的結果，步驟是：

1. 把資料物件轉成 JSON 字串。
2. 做 URL encode（PHP `urlencode` 的規則：空白變成 `+`）。
3. 用 AES-128-CBC（PKCS7 補位）加密，金鑰是 HashKey、IV 是 HashIV。
4. 轉成 Base64。

回應也是同樣的外層格式：先看 `TransCode` 是不是 `1`（傳輸成功），再把 `Data` 反向解密（Base64 → AES 解密 → URL decode → JSON），裡面的 `RtnCode` 等於 `1` 才代表這次操作成功。

## 三、Node.js 加解密範例

以下用 Node.js 內建的 `crypto` 模組，不需要額外套件（Node 18 以上內建 `fetch`）：

```js
const crypto = require("crypto");

const MERCHANT_ID = process.env.ECPAY_INVOICE_MERCHANT_ID; // 測試：2000132
const HASH_KEY = process.env.ECPAY_INVOICE_HASH_KEY;
const HASH_IV = process.env.ECPAY_INVOICE_HASH_IV;
const BASE = "https://einvoice-stage.ecpay.com.tw"; // 正式環境改成 einvoice.ecpay.com.tw

// 仿照 PHP urlencode：空白轉 +，並編碼 !'()*~
function phpUrlEncode(s) {
  return encodeURIComponent(s)
    .replace(/[!'()*~]/g, (c) => "%" + c.charCodeAt(0).toString(16).toUpperCase())
    .replace(/%20/g, "+");
}

function encryptData(obj) {
  const cipher = crypto.createCipheriv("aes-128-cbc", HASH_KEY, HASH_IV);
  const plain = phpUrlEncode(JSON.stringify(obj));
  return Buffer.concat([cipher.update(plain, "utf8"), cipher.final()]).toString("base64");
}

function decryptData(b64) {
  const d = crypto.createDecipheriv("aes-128-cbc", HASH_KEY, HASH_IV);
  const plain = Buffer.concat([d.update(Buffer.from(b64, "base64")), d.final()]).toString("utf8");
  return JSON.parse(decodeURIComponent(plain.replace(/+/g, " ")));
}

async function callEcpay(path, data) {
  const body = {
    MerchantID: MERCHANT_ID,
    RqHeader: { Timestamp: Math.floor(Date.now() / 1000) },
    Data: encryptData({ MerchantID: MERCHANT_ID, ...data }),
  };
  const res = await fetch(BASE + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const json = await res.json();
  if (json.TransCode !== 1) throw new Error("傳輸失敗：" + json.TransCode + " " + json.TransMsg);
  return decryptData(json.Data); // { RtnCode, RtnMsg, ... }
}
```

PHP 的寫法概念相同：`urlencode(json_encode($data))` 後用 `openssl_encrypt($str, 'AES-128-CBC', $hashKey, 0, $hashIV)`（第四個參數為 0 時輸出即為 Base64）。

## 四、開立發票（/B2CInvoice/Issue）

常用欄位如下（實際必填規則請以官方文件為準）：

| 欄位 | 說明 |
| --- | --- |
| RelateNumber | 你的訂單編號，不可重複，之後也能用它查詢發票 |
| CustomerIdentifier | 買方統一編號，開給公司（B2B）時填寫，一般消費者留空 |
| CustomerName / CustomerAddr / CustomerPhone / CustomerEmail | 買方資料 |
| Print | 是否列印紙本：`0` 不列印、`1` 列印 |
| Donation / LoveCode | 是否捐贈與受贈單位的愛心碼 |
| CarrierType / CarrierNum | 載具：空白為無載具、`1` 綠界會員載具、`2` 自然人憑證、`3` 手機條碼 |
| TaxType | 課稅別：`1` 應稅、`2` 零稅率、`3` 免稅、`9` 混合 |
| SalesAmount | 發票總金額 |
| InvType | 字軌類別，一般稅額為 `07` |
| vat | 商品單價是否含稅，`1` 為含稅 |
| Items | 商品明細陣列，每筆含 ItemSeq、ItemName、ItemCount、ItemWord（單位）、ItemPrice、ItemTaxType、ItemAmount |

幾個容易出錯的地方：

- **有載具或捐贈的發票不能列印**，這時 `Print` 要填 `0`。
- **Items 是 JSON 陣列**，不是用符號串起來的字串。
- **明細加總要等於 SalesAmount**，金額對不上就會被退件。
- **產品服務別（ProductServiceID）**：綠界在 2024 年新增了這個參數。開源專案 paid-tw/einvoice 的實測紀錄指出，公開測試特店的字軌綁定產品服務別，不帶這個參數會收到「查無可使用字軌或發票號碼」，容易被誤以為測試號碼用完了。我們測試時帶入 `A00001` 可以正常開立。

範例：

```js
const issue = await callEcpay("/B2CInvoice/Issue", {
  RelateNumber: "ORDER20261216001",
  CustomerID: "",
  CustomerIdentifier: "",
  CustomerName: "王小明",
  CustomerAddr: "",
  CustomerPhone: "",
  CustomerEmail: "buyer@example.com",
  Print: "0",
  Donation: "0",
  LoveCode: "",
  CarrierType: "1",
  CarrierNum: "",
  TaxType: "1",
  SalesAmount: 100,
  InvoiceRemark: "",
  InvType: "07",
  vat: "1",
  ProductServiceID: "A00001", // 測試特店需要，正式環境依你的設定
  Items: [
    { ItemSeq: 1, ItemName: "測試商品", ItemCount: 1, ItemWord: "個",
      ItemPrice: 100, ItemTaxType: "1", ItemAmount: 100 },
  ],
});
// 成功時：issue.RtnCode === 1，並帶回 InvoiceNo（發票號碼）、InvoiceDate（開立時間）
```

**請把 InvoiceNo 和 InvoiceDate 存進你的訂單資料**，之後作廢、折讓都需要這兩個值。

## 五、作廢發票（/B2CInvoice/Invalid）

整筆訂單取消時作廢發票，欄位很少：

```js
await callEcpay("/B2CInvoice/Invalid", {
  InvoiceNo: "（開立時拿到的發票號碼）",
  InvoiceDate: "2026-12-16", // 開立日期
  Reason: "訂單取消",
});
```

`Reason` 不要寫太長，paid-tw/einvoice 的驗證規則限制在 20 個字以內。

## 六、折讓（/B2CInvoice/Allowance）

部分退款、部分退貨時，不作廢整張發票，而是開立折讓。綠界有兩種方式：

1. **一般開立折讓**（`/B2CInvoice/Allowance`）：直接開立，立即拿到折讓單號。
2. **線上折讓**（`/B2CInvoice/AllowanceByCollegiate`）：綠界寄 Email 給買方，買方點連結確認後才成立。

一般開立折讓的範例：

```js
const allow = await callEcpay("/B2CInvoice/Allowance", {
  InvoiceNo: "（發票號碼）",
  InvoiceDate: "2026-12-16",
  AllowanceNotify: "N",       // 通知方式：S 簡訊、E 電子郵件、A 都通知、N 不通知
  CustomerName: "王小明",
  AllowanceAmount: 30,         // 折讓金額
  Items: [
    { ItemSeq: 1, ItemName: "測試商品", ItemCount: 1, ItemWord: "個",
      ItemPrice: 30, ItemTaxType: "1", ItemAmount: 30 },
  ],
});
// 成功時帶回 IA_Allow_No（折讓單號），請存起來
```

如果折讓開錯了，用 `/B2CInvoice/AllowanceInvalid` 作廢折讓，需要 `InvoiceNo`、`AllowanceNo`（折讓單號）和 `Reason`。還沒被買方確認的線上折讓，則用 `/B2CInvoice/AllowanceInvalidByCollegiate` 取消。

## 七、實測：已折讓的發票不能直接作廢

我們在測試環境跑了這個順序：

1. 開立一張 100 元的發票 → `RtnCode 1`「開立發票成功」
2. 對這張發票折讓 30 元 → `RtnCode 1`「折讓單資料新增成功」
3. 直接作廢發票 → `RtnCode 5070450`，訊息是「該發票已被折讓過，無法直接作廢發票並請確認該發票所開立的折讓單是否全部已作廢」
4. 先作廢折讓 → `RtnCode 1`「該折讓單已作廢」
5. 再作廢發票 → `RtnCode 1`「作廢發票成功」

所以你的退款流程要先判斷：這張發票有沒有開過折讓？如果有，**要先把折讓全部作廢，才能作廢發票**。這是很多自寫系統上線後才發現的問題。

## 八、查詢發票（/B2CInvoice/GetIssue）

可以用 `RelateNumber`（你的訂單編號）查，或用 `InvoiceNo` + `InvoiceDate` 查。查不到時會回傳「查無發票資料」。建議在開立 API 逾時、不確定有沒有開成功的時候，先用訂單編號查詢，避免重複開立。

## 九、上線前檢查清單

- HashKey、HashIV 放在伺服器端，正式與測試環境分開設定
- 主機時間已校正（Timestamp 偏差會被拒絕）
- 每筆訂單只開一次發票：用 RelateNumber 防重複，逾時先查詢再重試
- InvoiceNo、InvoiceDate、折讓單號都有存進資料庫
- 退款流程處理「先作廢折讓，再作廢發票」
- 有載具或捐贈時 Print 填 0
- 明細加總等於 SalesAmount

## 參考資料

- [綠界 B2C 電子發票 API 技術文件](https://developers.ecpay.com.tw/?p=7809)（官方）
- [ECPay Ecommerce for WooCommerce 外掛頁面](https://wordpress.org/plugins/ecpay-ecommerce-for-woocommerce/)（官方公開的測試串接參數）
- [paid-tw/einvoice](https://github.com/paid-tw/einvoice)（MIT 授權的開源電子發票 SDK，含綠界轉接器與測試環境實測紀錄）
