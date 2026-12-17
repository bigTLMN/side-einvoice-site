---
title: 藍新金流 MPG 串接教學：TradeInfo 加密、TradeSha 驗證與 NotifyURL
short: 藍新金流 MPG 串接教學
slug: newebpay-mpg-tutorial
description: 藍新金流幕前支付完整流程：準備測試環境、建立付款參數、AES-256-CBC 加密 TradeInfo、SHA-256 計算 TradeSha、接收 NotifyURL 與驗證訂單。附 Node.js、Python 範例及常見錯誤排查。
date: 2026-12-17
updated: 2026-12-17
tags: 藍新, 金流, TradeInfo, TradeSha, NotifyURL
topics: payment, security, webhook, debug
draft: false
---

藍新金流 MPG（幕前支付）的重點不只是把消費者帶到付款畫面，而是商店後端能正確產生付款資料、驗證通知，並且只在確認付款後更新訂單。本篇從建立付款到後端接收通知，整理一條完整的開發路徑。

> [!WARNING]
> **先確認你取得的手冊版本。** 本文程式片段採官方整合版 NDNF-1.1.6 §4.1 的標準 AES-CBC 16-byte PKCS7 填充。官方下載區另列 NDNF-1.2.6，正式串接時應以你實際取得的最新手冊與商店設定核對所有欄位。本站既有 TradeInfo 工具對照舊版 MPG_1.1.1 的 32-byte 自訂填充，兩者不可視為通用。本文的程式範例僅做離線驗證，沒有向藍新送出交易。

## 交易流程：前端導轉，後端確認

1. 商店後端根據資料庫中的訂單計算金額、建立唯一訂單編號，先記錄為待付款。
2. 後端組出交易參數，使用商店的 HashKey、HashIV 加密 TradeInfo，再計算 TradeSha。
3. 瀏覽器只取得已組好的付款表單，導往藍新支付頁；商店的金鑰留在伺服器。
4. 消費者完成付款或取得繳費資訊後，可能經由結果頁返回商店；這一步不直接代表付款成功。
5. 商店在 NotifyURL 收到背景通知，驗證 TradeSha、解密 TradeInfo，再核對商店、訂單、金額及交易結果。
6. 以資料庫交易與唯一約束確保重複通知不會造成重複出貨或開立發票。

## 先準備測試環境

請到[藍新官方 API 文件下載區](https://www.newebpay.com/website/Page/content/download_api)取得幕前支付手冊，確認商店是否已開通所需的付款方式，以及測試用的商店代號、HashKey 與 HashIV。

依 NDNF-1.1.6 §4.2，MPG 付款網址如下；正式使用前再核對最新版本：

| 環境 | 付款表單送出位置 |
| --- | --- |
| 測試 | `https://ccore.newebpay.com/MPG/mpg_gateway` |
| 正式 | `https://core.newebpay.com/MPG/mpg_gateway` |

將測試與正式金鑰分開設定，不要寫進前端 JavaScript、Git、錯誤訊息或分析工具。HashKey 和 HashIV 需分別為 32、16 個 UTF-8 位元組，程式不應自動補齊或截斷。

## 建立付款參數

下表為 NDNF-1.1.6 §4.2.1 的基本概念，不是完整欄位表。實際開通的付款方式可能另有條件，請查最新手冊。

| 欄位 | 用途 |
| --- | --- |
| MerchantID | 商店代號，應與外層表單相符 |
| RespondType | 回覆資料格式，例如 JSON 或 String |
| TimeStamp | 當前 Unix 秒數，不是毫秒 |
| Version | 對應的交易 API 版本；本文舊版參考使用 2.0 |
| MerchantOrderNo | 商店訂單編號，由後端產生並防止重複 |
| Amt | 訂單金額，由伺服器信任的訂單資料取得 |
| ItemDesc | 商品或交易說明 |
| NotifyURL | 商店接收背景付款通知的公開 HTTPS 網址 |
| ReturnURL | 消費者付款流程返回商店的結果頁 |
| CustomerURL | 非即時支付取號資訊的返回位置，與付款成功通知不同 |

交易參數先組成表單編碼字串再加密，不要把編碼過的值重複編碼。若收到加密後的 TradeInfo，驗證 TradeSha 時必須使用收到的原始密文字串，不能先轉換大小寫。

## TradeInfo 和 TradeSha 有什麼差別

| | TradeInfo | TradeSha |
| --- | --- | --- |
| 目的 | 加密交易資料 | 驗證交易密文 |
| 演算法 | AES-256-CBC | SHA-256 |
| 輸入 | 表單編碼後的交易資料、HashKey、HashIV | HashKey、完整 TradeInfo、HashIV |
| 結果 | 十六進位密文 | 大寫十六進位雜湊 |
| 能否表示付款成功 | 不能 | 不能 |

TradeSha 的組合格式是 `HashKey={key}&{TradeInfo}&HashIV={iv}`，其中 TradeInfo 前面不加欄位名稱。這不是綠界 CheckMacValue：不做綠界式的排序、整串 URL encode 或轉小寫。

### 為什麼兩種填充結果可能不同

AES 的區塊大小是 16 bytes。NDNF 範例採標準 PKCS7；舊 MPG_1.1.1 示例則自行以 32-byte 倍數填充，然後關閉加密函式內建的填充。以 15 個位元組明文為例，前者補 1 個位元組，後者補 17 個，因此密文不一定相同。即使某一組測試向量相符，也不表示全部長度都相容。

- [TradeInfo 加解密工具](/tools/newebpay-tradeinfo/)：舊版 MPG_1.1.1／32-byte。
- [TradeSha 計算器](/tools/newebpay-tradesha/)：比較完整密文的檢查值；保留原始大小寫。
- [API 錯誤代碼查詢](/tools/api-error-codes/)：查找藍新已核對官方來源的代碼。

## Node.js 範例

以下為後端使用的 NDNF 標準 PKCS7 運算函式，使用 Node.js 內建的 crypto。輸入的 query 必須已按手冊組好；不包含 HTTP 交易或背景通知路由。

```js
const crypto = require("node:crypto");

function keyBytes(hashKey, hashIV) {
  const key = Buffer.from(hashKey, "utf8");
  const iv = Buffer.from(hashIV, "utf8");
  if (key.length !== 32 || iv.length !== 16) {
    throw new Error("Invalid key or IV length");
  }
  return { key, iv };
}

function encryptTradeInfo(query, hashKey, hashIV) {
  const { key, iv } = keyBytes(hashKey, hashIV);
  const cipher = crypto.createCipheriv("aes-256-cbc", key, iv);
  return Buffer.concat([
    cipher.update(query, "utf8"),
    cipher.final()
  ]).toString("hex");
}

function tradeSha(info, hashKey, hashIV) {
  keyBytes(hashKey, hashIV);
  return crypto.createHash("sha256")
    .update("HashKey=" + hashKey + "&" + info + "&HashIV=" + hashIV, "utf8")
    .digest("hex").toUpperCase();
}

function verifyAndDecrypt(info, sha, hashKey, hashIV) {
  const { key, iv } = keyBytes(hashKey, hashIV);
  if (!/^(?:[0-9a-fA-F]{32})+$/.test(info) ||
      !/^[0-9a-fA-F]{64}$/.test(sha)) {
    throw new Error("Invalid input format");
  }
  const expected = Buffer.from(tradeSha(info, hashKey, hashIV), "hex");
  if (!crypto.timingSafeEqual(expected, Buffer.from(sha, "hex"))) {
    throw new Error("TradeSha mismatch");
  }
  const decipher = crypto.createDecipheriv("aes-256-cbc", key, iv);
  const bytes = Buffer.concat([
    decipher.update(Buffer.from(info, "hex")),
    decipher.final()
  ]);
  return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
}
```

## Python 範例

使用 Python 的 cryptography 套件，請在專案虛擬環境安裝並管理版本。這段與 Node.js 版本使用相同的 16-byte PKCS7 填充。

```python
import hashlib
import hmac
import re

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.padding import PKCS7


def key_bytes(hash_key, hash_iv):
    key, iv = hash_key.encode("utf-8"), hash_iv.encode("utf-8")
    if len(key) != 32 or len(iv) != 16:
        raise ValueError("Invalid key or IV length")
    return key, iv


def encrypt_trade_info(query, hash_key, hash_iv):
    key, iv = key_bytes(hash_key, hash_iv)
    padder = PKCS7(128).padder()
    padded = padder.update(query.encode("utf-8")) + padder.finalize()
    enc = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    return (enc.update(padded) + enc.finalize()).hex()


def trade_sha(info, hash_key, hash_iv):
    key_bytes(hash_key, hash_iv)
    raw = f"HashKey={hash_key}&{info}&HashIV={hash_iv}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest().upper()


def verify_and_decrypt(info, sha, hash_key, hash_iv):
    key, iv = key_bytes(hash_key, hash_iv)
    if not re.fullmatch(r"(?:[0-9a-fA-F]{32})+", info):
        raise ValueError("Invalid TradeInfo")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", sha):
        raise ValueError("Invalid TradeSha")
    if not hmac.compare_digest(trade_sha(info, hash_key, hash_iv), sha.upper()):
        raise ValueError("TradeSha mismatch")
    dec = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    padded = dec.update(bytes.fromhex(info)) + dec.finalize()
    unpadder = PKCS7(128).unpadder()
    return (unpadder.update(padded) + unpadder.finalize()).decode("utf-8")
```

## 產生付款表單

後端產生 TradeInfo 和 TradeSha 後，才將下列外層欄位送往測試 MPG 網址：

| 欄位 | 值 |
| --- | --- |
| MerchantID | 同一個商店代號 |
| TradeInfo | 已加密的交易資料 |
| TradeSha | 依該密文算出的雜湊 |
| Version | 與交易規格相符的 API 版本 |

HTML 表單採 POST；action 只能由伺服器固定為選定環境的官方付款網址，hidden input 值必須經過 HTML 屬性跳脫。前端不需要也不應收到 HashKey 或 HashIV。

不要把本篇的離線測試向量當成真實付款表單；使用你的測試商店與最新手冊做端對端測試。

## 收到 NotifyURL 怎麼驗證

建議使用以下順序，避免付款通知被偽造或重複處理：

1. 限制請求大小，依官方指定格式解析外層欄位；拒絕重複欄位、缺少 TradeInfo／TradeSha 的格式。
2. 用該商店設定的金鑰重算 TradeSha，確認一致才嘗試解密。任何驗證或解密錯誤均不得更改訂單。
3. 依原先指定的 RespondType 解析解密內容；驗證商店代號及訂單編號均與資料庫吻合。
4. 核對實際交易結果、金額與資料庫中的待付款訂單；不要只看外層 Status，或把取得繳費代碼當作入帳。
5. 在同一資料庫交易中執行冪等更新；遇到已處理的通知，不可重複出貨或開立發票。
6. 按你使用的藍新版本回覆所要求的 HTTP 結果；無法確認時走官方交易查詢流程，不套用綠界 ReturnURL 的回應規則。

若要檢查通知格式，請先以合成資料使用[Webhook Payload 檢視器](/tools/webhook-inspector/)。既有工具解密仍有 MPG 版本限制，勿將正式金鑰或客戶付款資料放入共享除錯服務。

## 常見錯誤與排查方法

| 現象 | 先檢查什麼 |
| --- | --- |
| TradeInfo 無法解密 | 金鑰位元組長度、填充版本、Hex 密文有無截斷 |
| TradeSha 不一致 | 是否使用同一密文原始大小寫與正確金鑰；組合格式是否正確 |
| 測試付款失敗 | 商店與測試主機是否配套、時間戳記、API 版本和開通的付款方式 |
| 返回網站卻未更新訂單 | NotifyURL 是否能從外部存取、通知驗證是否失敗、金額與訂單是否吻合 |
| 取得繳費代碼但沒有出貨 | 非即時付款應等候實際付款通知或官方查詢結果 |
| 付款後重複更新 | 資料庫唯一約束與冪等處理是否正確 |

不要為了讓測試成功，關閉 TradeSha 驗證、忽略金額不符或把全部交易都改成付款成功。

## 上線前檢查清單

- 已用最新官方手冊確認 API 版本、付款方式、欄位及通知回應規則。
- 已使用測試商店走過付款成功、失敗、未付款、金額不符、偽造通知和重複通知情境。
- 正式環境金鑰僅由後端保存，日誌不寫入完整密文、金鑰或付款個資。
- NotifyURL 使用正式 HTTPS、可從外部存取，並可安全處理重試。
- 非即時支付與立即支付有明確的訂單狀態；退款與發票處理分開核對。
- 已保存回滾及對帳流程，任何未驗證交易不得直接出貨。

## 參考資料

- [藍新官方 API 文件下載區](https://www.newebpay.com/website/Page/content/download_api)：最新版本請自官方入口取得。
- [藍新線上交易─幕前支付技術串接手冊 NDNF-1.1.6（官方 PDF）](https://www.newebpay.com/website/Page/download_file?name=%E7%B7%9A%E4%B8%8A%E4%BA%A4%E6%98%93%E2%94%80%E5%B9%95%E5%89%8D%E6%94%AF%E4%BB%98%E6%8A%80%E8%A1%93%E4%B8%B2%E6%8E%A5%E6%89%8B%E5%86%8A_NDNF-1.1.6.pdf)：§3.1–3.2、§4.1.1–4.1.4、§4.2。本文根據可核對的版本整理；最新版本仍需逐欄確認。
