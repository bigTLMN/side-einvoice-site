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
> **先確認商店的加密模式與手冊版本。** 本文依 NDNF-1.2.6（2026-10-01，§4.1、§4.2、§6）整理，只示範 `EncryptType=0` 的 AES-256-CBC 標準 16-byte PKCS7。手冊的請求欄位表指定 Version=2.3，但加密測試向量與部分舊範例仍使用 2.0；不可直接用舊向量當成現行交易表單。EncryptType=1 是 AES/GCM，不在本文程式的支援範圍。本站既有 TradeInfo 工具對照舊版 MPG_1.1.1 的 32-byte 自訂填充，兩者不可視為通用。本文程式只做離線驗證，沒有向藍新送出交易。

## 交易流程：前端導轉，後端確認

1. 商店後端根據資料庫中的訂單計算金額、建立唯一訂單編號，先記錄為待付款。
2. 後端組出交易參數，使用商店的 HashKey、HashIV 加密 TradeInfo，再計算 TradeSha。
3. 瀏覽器只取得已組好的付款表單，導往藍新支付頁；商店的金鑰留在伺服器。
4. 消費者完成付款或取得繳費資訊後，可能經由結果頁返回商店；這一步不直接代表付款成功。
5. 商店在 NotifyURL 收到背景通知，驗證 TradeSha、解密 TradeInfo，再核對商店、訂單、金額及交易結果。
6. 以資料庫交易與唯一約束確保重複通知不會造成重複出貨或開立發票。

## 先準備測試環境

請到[藍新官方 API 文件下載區](https://www.newebpay.com/website/Page/content/download_api)取得幕前支付手冊，確認商店是否已開通所需的付款方式，以及測試用的商店代號、HashKey 與 HashIV。

依 NDNF-1.2.6 §4.2，MPG 付款網址如下：

| 環境 | 付款表單送出位置 |
| --- | --- |
| 測試 | `https://ccore.newebpay.com/MPG/mpg_gateway` |
| 正式 | `https://core.newebpay.com/MPG/mpg_gateway` |

將測試與正式金鑰分開設定，不要寫進前端 JavaScript、Git、錯誤訊息或分析工具。HashKey 和 HashIV 需分別為 32、16 個 UTF-8 位元組，程式不應自動補齊或截斷。

## 建立付款參數

下表整理 NDNF-1.2.6 §4.2.1 的基本交易欄位，不是完整欄位表。實際開通的付款方式可能另有條件，請查手冊。

| 欄位 | 用途 |
| --- | --- |
| MerchantID | 商店代號，應與外層表單相符 |
| RespondType | 回覆資料格式，例如 JSON 或 String |
| TimeStamp | 當前 Unix 秒數，不是毫秒；手冊允許誤差 120 秒 |
| Version | 請求欄位表指定 2.3；外層與 TradeInfo 內的版本一致 |
| MerchantOrderNo | 由後端產生，限英數及底線、最多 30 字元，同一商店不得重複 |
| Amt | 新台幣整數金額，由伺服器信任的訂單資料取得 |
| ItemDesc | 商品或交易說明，UTF-8、最多 50 字元，避免斷行及特殊符號 |
| NotifyURL | 商店接收背景付款通知的公開 HTTPS 網址 |
| ReturnURL | 消費者付款流程返回商店的結果頁 |
| CustomerURL | 非即時支付取號資訊的返回位置，與付款成功通知不同 |

NotifyURL 與 ReturnURL 請使用不同網址，本文建議正式環境使用 HTTPS（手冊接受的連接埠為 80、443）。逐筆 API 參數與商店後台同時設定時，以 API 參數為準。若使用 P3D=1，依手冊同時提供 NotifyURL 與 ReturnURL；Passkey 另需開通。

交易參數先按 PHP http_build_query 的表單編碼規則串成字串再加密，不要把編碼過的值重複編碼。若收到加密後的 TradeInfo，驗證 TradeSha 時必須使用收到的原始密文字串，不能先轉換大小寫。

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

AES 的區塊大小是 16 bytes。NDNF-1.2.6 §4.1.1 的 CBC 範例採標準 PKCS7；舊 MPG_1.1.1 示例則自行以 32-byte 倍數填充，然後關閉加密函式內建的填充。以 15 個位元組明文為例，前者補 1 個位元組，後者補 17 個，因此密文不一定相同。即使某一組測試向量相符，也不表示全部長度都相容。

- [TradeInfo 加解密工具](/tools/newebpay-tradeinfo/)：舊版 MPG_1.1.1／32-byte。
- [TradeSha 計算器](/tools/newebpay-tradesha/)：比較完整密文的檢查值；保留原始大小寫。
- [API 錯誤代碼查詢](/tools/api-error-codes/)：查找藍新已核對官方來源的代碼。

## Node.js 範例

以下為後端使用的 NDNF 標準 PKCS7 運算函式，使用 Node.js 內建的 crypto。buildTradeQuery 接收有順序的字串欄位陣列，先組出與 PHP http_build_query 對應的 query，再傳入 encryptTradeInfo；不包含 HTTP 交易或背景通知路由。

```js
const crypto = require("node:crypto");

function buildTradeQuery(pairs) {
  const seen = new Set();
  const encode = s => encodeURIComponent(s)
    .replace(/[!'()*~]/g, c => "%" + c.charCodeAt(0).toString(16).toUpperCase())
    .replace(/%20/g, "+");
  return pairs.map(([k, v]) => {
    if (typeof k !== "string" || typeof v !== "string" || !k || seen.has(k)) {
      throw new Error("Invalid or duplicate field");
    }
    seen.add(k);
    return encode(k) + "=" + encode(v);
  }).join("&");
}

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
from urllib.parse import quote_plus

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.padding import PKCS7


def build_trade_query(pairs):
    seen = set()
    result = []
    def encode(s):
        return quote_plus(s, safe="").replace("~", "%7E")
    for k, v in pairs:
        if not isinstance(k, str) or not isinstance(v, str) or not k or k in seen:
            raise ValueError("Invalid or duplicate field")
        seen.add(k)
        result.append(encode(k) + "=" + encode(v))
    return "&".join(result)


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
| Version | 2.3（§4.2.1 欄位表；與內層一致） |
| EncryptType | 0（本文 CBC/PKCS7 模式；不得帶 1 使用 GCM） |

HTML 表單採瀏覽器前景 POST；官方 §6 不允許以 iframe、proxy 或幕後 HTTP POST 代替付款頁導轉。action 只能由伺服器固定為選定環境的官方付款網址，hidden input 值必須經過 HTML 屬性跳脫。前端不需要也不應收到 HashKey 或 HashIV。

不要把本篇的離線測試向量當成真實付款表單；使用你的測試商店與最新手冊做端對端測試。

## 收到 NotifyURL 怎麼驗證

建議使用以下順序，避免付款通知被偽造或重複處理：

1. 限制請求大小，依官方指定格式解析外層欄位；拒絕重複欄位、缺少 TradeInfo／TradeSha 的格式。
2. 確認通知符合商店預期的 CBC 模式（EncryptType 缺省或 0；1 為 GCM 須使用另一套處理）。用該商店設定的金鑰重算 TradeSha，確認一致才嘗試解密。任何驗證或解密錯誤均不得更改訂單。
3. 依原先指定的 RespondType 解析解密內容；JSON 回覆的交易欄位位於 Result，String 回覆依表單編碼解析，拒絕重複欄位。驗證商店代號及訂單編號均與資料庫吻合。
4. 只以驗證後的 NotifyURL 結果判定交易，核對解密內容中的狀態、金額與資料庫訂單；不要只看外層 Status，或把取得繳費代碼當作入帳。NDNF-1.2.6 新增 BNPL 人工審核的特殊情境：ReturnURL 可能顯示 SUCCESS 但仍待付款，必須檢查其 TradeStatus（0 未付款、1 付款成功、2 付款失敗），等待審核後的 NotifyURL。
5. 在同一資料庫交易中執行冪等更新；遇到已處理的通知，不可重複出貨或開立發票。
6. 通知成功處理或已冪等處理完成後回應 HTTP 200。手冊 §6 說明藍新以 HTTP 200 判定 Notify 送達成功，未成功時會依其重試機制再送（文件列三次 Retry）。未確認的交易應走官方交易查詢與對帳流程；不套用綠界 ReturnURL 的回應規則。

若要檢查通知格式，請先以合成資料使用[Webhook Payload 檢視器](/tools/webhook-inspector/)。既有工具解密仍有 MPG 版本限制，勿將正式金鑰或客戶付款資料放入共享除錯服務。

## 常見錯誤與排查方法

| 現象 | 先檢查什麼 |
| --- | --- |
| TradeInfo 無法解密 | 金鑰位元組長度、填充版本、Hex 密文有無截斷 |
| TradeSha 不一致 | 是否使用同一密文原始大小寫與正確金鑰；組合格式是否正確 |
| 測試付款失敗 | 商店與測試主機是否配套、120 秒時間差、API 版本、EncryptType 和開通的付款方式 |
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
- 《線上交易─幕前支付技術串接手冊》標準版 NDNF-1.2.6（2026-10-01）：§3.1–3.2（交易流程）、§4.1.1–4.1.4（運算與表單）、§4.2.1–4.2.3（交易與回傳欄位）、§6（常見問題）。可由上述官方下載區取得；本文依提供的該版手冊整理，未重新下載比對檔案雜湊。
