---
title: 綠界物流超商取貨教學｜7-ELEVEN／全家貨態代碼、電子地圖與 API 串接
short: 綠界超商取貨物流 API 串接教學
slug: ecpay-logistics-cvs-tutorial
description: 綠界物流超商取貨（7-ELEVEN、全家、萊爾富 B2C／C2C）串接教學：整理常用貨態代碼（RtnCode）對照表、門市電子地圖（/Express/map）、建單（/Express/Create）、MD5 CheckMacValue 與 ServerReplyURL 通知驗證，附 Node.js、Python 範例。
date: 2026-12-18
updated: 2026-12-18
tags: 綠界, 物流, 超商取貨, 電子地圖, CheckMacValue
topics: logistics, security, webhook, debug
draft: false
---

自架網站串接綠界（ECPay）超商取貨時，最常踩到的坑有三個：**門市電子地圖跳轉後沒收到門市代碼**、**把金流的 SHA256 檢查碼套到物流的 MD5 檢查碼**，以及 **ServerReplyURL 沒回傳純文字 `1|OK` 導致綠界不斷重送通知**。

這篇依綠界開發者文件（國內物流表單版），整理從測試環境準備、開啟超商電子地圖、幕後建立門市訂單，到接收貨態通知的完整流程，並附上經官方測試向量驗證的 Node.js 與 Python 程式碼。

> [!WARNING]
> **先確認串接的是「國內物流表單版」還是「全方位物流 JSON 版」。** 本文整理的是綠界國內物流表單介接（`/Express/map`、`/Express/Create`），採用 `application/x-www-form-urlencoded` 與 **MD5 CheckMacValue**；若你使用的是全方位物流的 AES 加密 JSON 介面，欄位結構與回應格式不同，不可混用。文中的檢查碼程式已以官方範例參數做離線驗證，未向綠界測試環境送出實單。

## 一、整體串接流程

超商取貨從結帳到取件，大致分為四個步驟：

1. **導轉超商電子地圖（`POST /Express/map`）**：消費者在結帳頁選擇超商類型（如 7-ELEVEN、全家）後，前端以表單 POST 導向綠界電子地圖頁，選完門市後由綠界將門市代碼與店名回傳到你的 `ServerReplyURL`。
2. **建立門市物流訂單（`POST /Express/Create`）**：訂單成立（或確認付款）後，你的後端帶入 `ReceiverStoreID`、寄件人／收件人資訊與 MD5 `CheckMacValue`，幕後呼叫綠界建立物流單，取得 `AllPayLogisticsID`（與 C2C 的寄貨編號 `CVSPaymentNo`）。
3. **出貨與列印託運單**：B2C 大宗寄件須先完成測標作業，C2C 店到店則依寄貨編號至超商機台列印寄件單出貨。
4. **接收貨態通知（`ServerReplyURL`）**：商品進物流中心、送達門市、消費者取件或逾期未取時，綠界以 Server POST 通知你的 `ServerReplyURL`；後端驗完 `CheckMacValue` 後，回應純文字 `1|OK`。

## 二、準備測試環境資訊

綠界在官方「測試介接資訊」文件中，區分了 **B2C（大宗寄倉）** 與 **C2C（店到店）** 兩組測試特店，**兩者的 `MerchantID`、`HashKey`、`HashIV` 與可使用的 `LogisticsSubType` 都不同**，切勿混用：

| 項目 | B2C 及宅配測試特店 | C2C 及宅配測試特店 |
| --- | --- | --- |
| `MerchantID` | `2000132` | `2000933` |
| `HashKey` | `5294y06JbISpM5x9` | `XBERn1YOvpM9nfZc` |
| `HashIV` | `v77hoKGq4kWxNNIS` | `h1ONHk4P4yqbl5LK` |
| 統一編號 | `53538851` | `59780857` |
| 可用超商子類型 | `FAMI`、`UNIMART`、`UNIMARTFREEZE`、`HILIFE` | `FAMIC2C`、`UNIMARTC2C`、`HILIFEC2C`、`OKMARTC2C` |

> [!NOTE]
> 以上僅供測試環境使用。正式環境的 `MerchantID`、`HashKey`、`HashIV` 請登入正式廠商管理後台，於「系統設定 → 系統介接設定 → 介接資訊」取得。

測試環境建立門市訂單時，官方文件提供以下測試用門市代碼：

- **7-ELEVEN 超商**：`131386`
- **7-ELEVEN 超商冷凍店取**：`896539`
- **全家**：`006598`
- **OK**：`1328`

## 三、第一步：導轉超商門市電子地圖（`/Express/map`）

### API 網址與傳輸格式

- **測試環境**：`https://logistics-stage.ecpay.com.tw/Express/map`
- **正式環境**：`https://logistics.ecpay.com.tw/Express/map`
- **HTTP Method**：`POST`（`Content-Type: application/x-www-form-urlencoded`）

> [!TIP]
> 呼叫 `/Express/map` **不需要** 傳送 `CheckMacValue`。若選擇後系統回傳「找不到加密金鑰，請確認是否有申請開通此物流方式」，通常是把 B2C 與 C2C 的 `MerchantID` 和 `LogisticsSubType` 配錯了。

### 常用 Request 參數

| 參數 | 必填 | 說明 |
| --- | --- | --- |
| `MerchantID` | 是 | 廠商編號（最多 10 碼） |
| `MerchantTradeNo` | 否 | 廠商交易編號（最多 20 碼，英數字大小寫混合，不可重複） |
| `LogisticsType` | 是 | 固定帶 `CVS`（超商取貨） |
| `LogisticsSubType` | 是 | B2C：`FAMI`、`UNIMART`、`UNIMARTFREEZE`、`HILIFE`；C2C：`FAMIC2C`、`UNIMARTC2C`、`HILIFEC2C` |
| `IsCollection` | 是 | 是否代收貨款：`N`（不代收）或 `Y`（代收） |
| `ServerReplyURL` | 是 | 消費者選完門市後，綠界以 POST 導回的網址（最多 200 碼） |
| `ExtraData` | 否 | 額外保留資訊（最多 20 碼），回傳時原值帶回，常用來對應購物車或暫存單號 |
| `Device` | 否 | `0` 為 PC（預設）、`1` 為 Mobile（7-ELEVEN 依此參數判斷；全家已整合 PC 與 Mobile） |

### 門市回傳欄位（POST 至 `ServerReplyURL`）

消費者選完門市後，綠界會將以下欄位 POST 到 `ServerReplyURL`（實務上會帶動瀏覽器回到你的網站，由該端點寫入暫存後再導回結帳頁）：

- `CVSStoreID`：超商店舖編號（最多 9 碼），建單時要填到 `ReceiverStoreID`
- `CVSStoreName`：超商店舖名稱（最多 10 碼）
- `CVSAddress`：超商店舖地址（最多 60 碼）
- `CVSTelephone`：超商店舖電話（注意：`UNIMART` 與 `UNIMARTC2C` **不會回傳**此欄位）
- `CVSOutSide`：`0` 本島、`1` 離島（僅 7-ELEVEN 與全家的 B2C／C2C 會回傳）
- `MerchantID`、`MerchantTradeNo`、`LogisticsSubType`、`ExtraData`

> [!WARNING]
> 官方文件特別提醒：**切勿用 `iframe` 嵌入電子地圖**，且消費者使用 iOS 裝置時**不要另開新視窗**，同時須允許 HTTP Cookie，否則容易無法正常選店或回傳失敗。

## 四、第二步：計算物流 CheckMacValue（使用 MD5）

這是最容易踩雷的地方。綠界全方位金流（AioCheckOut）預設使用 SHA256（詳見[綠界金流 CheckMacValue 檢查碼怎麼算？](/articles/ecpay-checkmacvalue-guide/)），但**國內物流表單版採用 MD5**。

依綠界官方「檢查碼機制說明」，計算步驟如下：

1. 移除 `CheckMacValue` 欄位，將其餘所有傳遞參數依鍵名第一個英文字母 **A 到 Z** 排序（不分大小寫），以 `&` 串接成 `Key=Value`。
2. 最前面加上 `HashKey=<你的HashKey>&`，最後面加上 `&HashIV=<你的HashIV>`。
3. 對整串字串做 URL Encode，並全部**轉為小寫**。
4. 將編碼結果調整為符合 .NET 編碼規則：空白為 `+`，且將 `%2d`、`%5f`、`%2e`、`%21`、`%2a`、`%28`、`%29` 還原成 `-`、`_`、`.`、`!`、`*`、`(`、`)`。
5. 以 **MD5** 計算雜湊值，再**轉為大寫**。

### Node.js 範例（已通過官方測試向量驗證）

```js
const crypto = require("crypto");

function ecpayLogisticsCheckMacValue(params, hashKey, hashIV) {
  const sortedKeys = Object.keys(params)
    .filter((k) => k !== "CheckMacValue")
    .sort((a, b) => a.toLowerCase().localeCompare(b.toLowerCase(), "en"));

  const raw =
    "HashKey=" + hashKey + "&" +
    sortedKeys.map((k) => k + "=" + (params[k] ?? "")).join("&") +
    "&HashIV=" + hashIV;

  const encoded = encodeURIComponent(raw)
    .toLowerCase()
    .replace(/%20/g, "+")
    .replace(/%2d/g, "-")
    .replace(/%5f/g, "_")
    .replace(/%2e/g, ".")
    .replace(/%21/g, "!")
    .replace(/%2a/g, "*")
    .replace(/%28/g, "(")
    .replace(/%29/g, ")");

  return crypto.createHash("md5").update(encoded, "utf8").digest("hex").toUpperCase();
}

// 官方文件範例參數（C2C 測試特店 2000933）
const sample = {
  MerchantID: "2000933",
  MerchantTradeNo: "A20130312153023",
  MerchantTradeDate: "2013/03/12 15:30:23",
  LogisticsType: "CVS",
  LogisticsSubType: "FAMIC2C",
  GoodsAmount: "1000",
  IsCollection: "N",
  ServerReplyURL: "https://www.ecpay.com.tw/ServerReplyURL",
  SenderName: "寄件者姓名",
  ReceiverName: "收件者姓名",
  ReceiverStoreID: "001779",
};

const mac = ecpayLogisticsCheckMacValue(sample, "XBERn1YOvpM9nfZc", "h1ONHk4P4yqbl5LK");
// 預期輸出：692FD6E2CDB539CCDB7206C76DC239AD
console.log(mac);
```

### Python 範例（已通過官方測試向量驗證）

```python
import hashlib
import urllib.parse


def ecpay_logistics_check_mac_value(params: dict, hash_key: str, hash_iv: str) -> str:
    sorted_items = sorted(
        ((k, "" if v is None else str(v)) for k, v in params.items() if k != "CheckMacValue"),
        key=lambda kv: kv[0].lower(),
    )
    raw = (
        f"HashKey={hash_key}&"
        + "&".join(f"{k}={v}" for k, v in sorted_items)
        + f"&HashIV={hash_iv}"
    )
    encoded = urllib.parse.quote_plus(raw).lower()
    for src, dst in (
        ("%2d", "-"),
        ("%5f", "_"),
        ("%2e", "."),
        ("%21", "!"),
        ("%2a", "*"),
        ("%28", "("),
        ("%29", ")"),
    ):
        encoded = encoded.replace(src, dst)
    return hashlib.md5(encoded.encode("utf-8")).hexdigest().upper()
```

以上兩段程式碼以官方文件測試參數實際執行後，皆產生與官方範例完全一致的結果：`692FD6E2CDB539CCDB7206C76DC239AD`。

## 五、第三步：幕後建立門市物流訂單（`/Express/Create`）

### API 網址與傳輸格式

- **測試環境**：`https://logistics-stage.ecpay.com.tw/Express/Create`
- **正式環境**：`https://logistics.ecpay.com.tw/Express/Create`
- **HTTP Method**：`POST`（`Content-Type: application/x-www-form-urlencoded`）

> [!TIP]
> 若要從後端**幕後建立訂單**，請**不要**填寫 `ClientReplyURL`。不填時，綠界會直接於 HTTP Response Body 回傳 `1|MerchantID=...&AllPayLogisticsID=...&CheckMacValue=...` 格式的字串；失敗時開頭為 `0|`。

### 關鍵 Request 參數與檢核規則

| 參數 | 必填 | 格式與注意事項 |
| --- | --- | --- |
| `MerchantID` | 是 | 廠商編號 |
| `MerchantTradeNo` | 否 | 唯一交易編號（最多 20 碼）；留空時由系統自動產生 |
| `MerchantTradeDate` | 是 | 交易時間，格式固定為 `yyyy/MM/dd HH:mm:ss` |
| `LogisticsType` | 是 | 固定帶 `CVS` |
| `LogisticsSubType` | 是 | 同電子地圖之子類型（C2C 另含 `OKMARTC2C`） |
| `GoodsAmount` | 是 | 商品金額整數，範圍 **1～20,000 元**；超限會回傳錯誤代碼 `10500040` |
| `IsCollection` | 否 | `N`（不代收，預設）或 `Y`（代收貨款） |
| `CollectionAmount` | 條件 | 7-ELEVEN（`UNIMART`、`UNIMARTC2C`、`UNIMARTFREEZE`）代收時須與 `GoodsAmount` 一致 |
| `GoodsName` | 條件 | `UNIMARTC2C`、`HILIFEC2C`、`OKMARTC2C` 不可為空；禁用特殊符號，中文／全形佔 2 字元，上限 50 |
| `SenderName` | 是 | 寄件人姓名，**4～10 字元（中文 2～5 字）**，不可含數字、符號或 emoji；C2C 勿填公司名稱以免退件無法憑證領取 |
| `SenderCellPhone` | 條件 | `UNIMARTC2C`、`HILIFEC2C`、`OKMARTC2C` 必填；須為 `09` 開頭 10 碼純數字 |
| `ReceiverName` | 是 | 收件人姓名，規則同 `SenderName`（中文 2～5 字，禁數字與符號） |
| `ReceiverCellPhone` | 是 | 收件人手機，`09` 開頭 10 碼純數字 |
| `ReceiverStoreID` | 是 | 由電子地圖取得的 6 碼超商門市代碼 |
| `ReturnStoreID` | 否 | 退貨門市代碼，僅 **7-ELEVEN C2C** 適用 |
| `ServerReplyURL` | 是 | 接收後續物流狀態通知的後端網址 |
| `CheckMacValue` | 是 | 依第四節規則計算之 MD5 檢查碼 |

### 解析幕後建單回應

建單成功時，回應字串開頭為 `1|`，後面是以 `&` 串接的查詢參數，例如：

```text
1|MerchantID=2000933&MerchantTradeNo=...&RtnCode=300&RtnMsg=訂單處理中(已收到訂單資料)&AllPayLogisticsID=...&CVSPaymentNo=...&CVSValidationNo=...&CheckMacValue=...
```

實務上記得保存以下欄位：

- `AllPayLogisticsID`：綠界物流交易編號，後續查詢、列印託運單與比對貨態通知都要靠它。
- `CVSPaymentNo`：C2C 寄貨編號。
- `CVSValidationNo`：**7-ELEVEN C2C** 才會回傳的驗證碼；交貨便代碼是 `CVSPaymentNo` 加上 `CVSValidationNo` 的組合。
- B2C 訂單的寄貨編號（`ShipmentNo`）不會在建單當下直接給齊，依官方文件須另外呼叫「物流訂單查詢 API」取得。

## 六、第四步：處理貨態通知（`ServerReplyURL`）

當物流狀態更新時，綠界會以 `POST`（`application/x-www-form-urlencoded`）將最新貨態送到建單時指定的 `ServerReplyURL`。

### 接收端必做三件事

1. **先驗 `CheckMacValue`**：用收到的全部欄位（排除 `CheckMacValue`）重算一次 MD5 檢查碼並比對，不符直接拒絕並記錄 log，不可更新訂單狀態。
2. **做好冪等處理（Idempotency）**：同一個狀態通知可能因網路重試或 7-ELEVEN 二次進店而多次送達，更新訂單狀態前須檢查是否已處理過。
3. **回應純文字 `1|OK`**：HTTP 200 回應主體必須是精確的 `1|OK`，**不可包含任何 HTML 標籤、換行或空白字元**。若未正確回應，綠界會進入排程重送（三次後延至隔天，自貨態更新日起最多維持三天）。

### 常用超商貨態代碼（`RtnCode`）

依綠界「物流狀態通知」官方文件整理常用代碼如下（完整清單與異動以綠界廠商管理後台「物流管理 → 物流貨態代碼查詢」為準）：

| 物流狀態 | 7-ELEVEN B2C | 7-ELEVEN C2C | 全家 B2C／C2C | 萊爾富 B2C／C2C |
| --- | --- | --- | --- | --- |
| 商品已送至物流中心 | `2030` | `2030` | `3024` | `3024` |
| 商品已送達門市 | `2063` | `2073` | `3018` | `3018` |
| 消費者成功取件 | `2067` | `2067` | `3022` | `3022` |
| 消費者七天未取件 | `2074` | `2074` | `3020` | `3020` |
| 包裹重新配達取件門市 | `2098` | `2098` | — | — |
| 包裹重新配達寄件門市 | — | `2099` | — | — |

> [!NOTE]
> 官方文件註明：**測試環境不提供模擬物流狀態通知**，且正式環境的貨態是由物流中心依排程批次傳給綠界，並非即時推送。若系統長時間沒收到貨態更新，建議搭配「查詢物流訂單 API」做定時反查。

## 七、常見錯誤與除錯清單

- **`CheckMacValue` 驗證失敗**：先檢查是否誤用金流的 SHA256；國內物流表單版必須用 **MD5**。其次檢查 `HashKey`／`HashIV` 是否與 B2C（`2000132`）或 C2C（`2000933`）特店編號對應，以及空白是否編碼成 `+` 而非 `%20`。
- **選地圖時出現「找不到加密金鑰，請確認是否有申請開通此物流方式」**：通常是特店開通類型與 `LogisticsSubType` 不符（例如用 C2C 特店帶了 `UNIMART` 而不是 `UNIMARTC2C`）。
- **建單回傳錯誤代碼 `10500040`（商品金額錯誤）**：`GoodsAmount` 超出 `1～20,000` 元範圍。
- **姓名欄位遭拒**：`SenderName`、`ReceiverName` 嚴格限制中文 2～5 字（總長度 4～10 字元），不可夾雜空白、標點符號、數字或 emoji；結帳頁表單建議先在前端與後端做格式檢查。
- **選店與建單間隔過久失敗**：若消費者選完門市後隔了很久才付款建單，該門市可能剛好關轉，建單前需做好失敗補選門市的處理。
- **正式環境無法建單**：確認綠界帳戶餘額是否足夠扣抵物流費，以及 B2C 大宗寄件是否已完成測標作業。

## 參考資料

- [綠界開發者文件：準備事項／測試介接資訊](https://developers.ecpay.com.tw/10087/)
- [綠界開發者文件：門市電子地圖（/Express/map）](https://developers.ecpay.com.tw/8795/)
- [綠界開發者文件：門市訂單建立（/Express/Create）](https://developers.ecpay.com.tw/8809/)
- [綠界開發者文件：附錄／檢查碼機制說明（MD5）](https://developers.ecpay.com.tw/7424/)
- [綠界開發者文件：查詢及通知／物流狀態通知](https://developers.ecpay.com.tw/7420/)
- [綠界開發者文件：附錄／物流狀態代碼一覽表](https://developers.ecpay.com.tw/7440/)
