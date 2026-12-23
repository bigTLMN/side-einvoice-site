---
title: 電商系統串接電子發票：防重複開立與 Webhook 冪等設計
slug: einvoice-webhook-idempotency
description: 說明金流付款通知重送、並行回呼、逾時重試與人工補單如何造成電子發票重複開立，並以冪等鍵、資料庫唯一約束、狀態機、非同步佇列與查詢對帳建立可落地的防護。
date: 2026-12-23
updated: 2026-12-23
tags: 電子發票, 冪等性, Webhook, 重複開立, RelateNumber, MerchantOrderNo, Transactional Outbox
draft: false
---
電商系統把「付款成功」接到「開立電子發票」時，真正危險的通常是同一張訂單被開出第二張發票。金流與發票服務商的通知機制會為了確保送達而重送；應用程式也可能在逾時後再呼叫一次開立 API。若後端只用「看到付款成功就開票」，會計帳、消費者載具與後續作廢、折讓都會一起出錯。這篇筆記整理一套實務上可落地的防重複開立與 Webhook 冪等設計，欄位名稱、重送次數與查詢介面請一律對照各服務商官方文件最新版本。

## 為什麼電子發票會被重複開立

重複開立很少是單一 bug，多半是「至少一次送達」加上「開立動作沒有冪等」。常見來源如下。

| 來源 | 典型情境 | 若沒有冪等保護會怎樣 |
| --- | --- | --- |
| 金流付款結果通知重送 | 你的伺服器已處理並回覆，但對方沒收到成功回應，於是再送同一筆通知 | 第二次通知再次觸發開立 |
| 並行回呼 | 瀏覽器導回頁、伺服器對伺服器通知、排程補查同時到達 | 兩個請求同時判斷「尚未開立」 |
| 開立 API 逾時重試 | 請求已送到服務商，你的程式只收到網路逾時，於是再打一次 | 服務商端可能已開立，本地卻以為失敗 |
| 人工補單 | 營運人員在後台按「補開發票」，同時自動流程也在跑 | 人工與系統各開一張 |
| 佇列至少一次投遞 | Worker 開完票、尚未 ack 就重啟，訊息被再消費 | 同一 job 執行兩次 |

金流 Webhook 與發票開立是兩段不同責任。金流通知只證明「這筆訂單可能已付款」；真正開票必須由你系統裡的發票狀態決定。除錯時可用本站的 [金流 Webhook Payload 檢視器](/tools/webhook-inspector/) 先看通知欄位與重送樣貌，再決定哪些欄位拿來當去重依據。綠界金流若需要核對檢查碼，可搭配 [綠界 CheckMacValue 計算器](/tools/ecpay-checkmacvalue/)。

## 冪等鍵：同一訂單永遠使用同一個自訂編號

冪等的核心是：無論 Webhook 來幾次、Worker 跑幾次，同一筆業務訂單對服務商永遠使用同一個自訂編號。

- 綠界電子發票開立時，商家自訂編號對應欄位為 `RelateNumber`。
- ezPay 電子發票開立時，商家自訂編號對應欄位為 `MerchantOrderNo`。

這兩個欄位請直接沿用你系統的 `order_id`（或固定規則轉出的單號），同一訂單重試、補送、對帳都不可換號。換號等於告訴服務商「這是另一筆新發票」，唯一性保護就失效。編號長度、字元限制、是否允許重複使用已作廢單號，以各服務商官方文件最新版本為準。綠界封包可先用 [綠界電子發票 API 封包產生器](/tools/ecpay-invoice-request/) 確認 `RelateNumber` 有帶入；加解密則可用 [綠界電子發票 AES 加解密工具](/tools/ecpay-invoice-aes/)。

實作上建議同時保存三層識別：

1. 內部 `order_id`：電商主鍵，狀態機與唯一約束都掛在這上面。
2. 服務商自訂編號：綠界用 `RelateNumber`，ezPay 用 `MerchantOrderNo`，值與 `order_id` 穩定對應。
3. 金流交易序號：用來去重付款通知，但不能取代發票自訂編號。

## 資料庫唯一約束：讓重複寫入在儲存層被擋下

應用程式的 `if not exists` 在並行下會失效。兩個請求可以同時讀到「尚未開立」，再各自去呼叫 API。因此發票主檔至少要有唯一約束，把「同一訂單只能有一筆有效開立意圖」變成資料庫保證。

```sql
-- PostgreSQL 範例；實際欄位請依你的 schema 調整
CREATE TABLE invoice_jobs (
    id              BIGSERIAL PRIMARY KEY,
    order_id        TEXT NOT NULL,
    provider        TEXT NOT NULL,          -- ecpay / ezpay
    custom_no       TEXT NOT NULL,          -- RelateNumber 或 MerchantOrderNo
    status          TEXT NOT NULL,          -- PENDING / ISSUING / ISSUED / FAILED
    invoice_no      TEXT,
    last_error      TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (order_id),
    UNIQUE (provider, custom_no)
);
```

Webhook 進來時，先嘗試插入，衝突就代表這筆訂單已經有開立流程：

```sql
INSERT INTO invoice_jobs (order_id, provider, custom_no, status)
VALUES ($1, $2, $3, 'PENDING')
ON CONFLICT (order_id) DO NOTHING;
```

MySQL 可用 `INSERT IGNORE` 或在唯一鍵衝突時讀回既有列。重點是：衝突後不要再開一張新發票，而是讀取現有 `status` 決定下一步。若狀態已是 `ISSUED`，直接回覆處理完成；若是 `ISSUING`，交給對帳流程；若是 `FAILED`，才允許在人工確認後重試，且仍使用同一個自訂編號。

付款通知本身也建議另建去重表，例如 `(provider, notify_id)` 或 `(provider, trade_no, notify_type)` 設 UNIQUE，避免同一則金流通知被當成新事件。通知裡到底有哪些穩定欄位，請以官方文件為準，不要自行假設每次重送都會帶同一個序號。

## 狀態機：PENDING → ISSUING → ISSUED / FAILED

狀態機用來描述「這張訂單的發票現在能不能被開」。建議最少四個狀態：

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> ISSUING: 條件更新成功，取得開立權
    ISSUING --> ISSUED: 開立成功，或查詢確認已開立
    ISSUING --> FAILED: 明確失敗且查詢確認未開立
    FAILED --> ISSUING: 人工或排程重試，仍用同一自訂編號
    ISSUED --> [*]
```

文字版流程：

1. Webhook 驗證通過且確認付款成立後，確保列存在且為 `PENDING`。
2. Worker 以條件更新把 `PENDING` 改成 `ISSUING`；更新筆數為 0 代表別人已接手或已完成。
3. 呼叫開立 API，自訂編號固定為該訂單的 `RelateNumber` 或 `MerchantOrderNo`。
4. 成功則寫入發票號碼並轉 `ISSUED`。
5. 收到明確業務失敗且查詢確認未開立，才轉 `FAILED`。
6. 逾時、連線中斷、回應無法解析：維持 `ISSUING`，改走查詢對帳，不可直接重打開立。

條件更新比「先查再改」安全：

```sql
UPDATE invoice_jobs
SET status = 'ISSUING',
    updated_at = now()
WHERE order_id = $1
  AND status IN ('PENDING', 'FAILED');
-- 影響列數必須為 1，否則放棄本次開立
```

成功入帳：

```sql
UPDATE invoice_jobs
SET status = 'ISSUED',
    invoice_no = $2,
    last_error = NULL,
    updated_at = now()
WHERE order_id = $1
  AND status = 'ISSUING';
```

`ISSUED` 之後，任何 Webhook、補單按鈕、佇列重跑都應變成空操作。後台若要重開，應先確認原發票已作廢或改走折讓，並留下操作紀錄，而不是把狀態直接改回 `PENDING`。

## 不要在 Webhook 請求內同步呼叫發票 API

Webhook 處理器的責任應縮到最小：驗證簽章或檢查碼、確認金額與訂單狀態、寫入去重與 Outbox、快速回覆服務商期待的成功內容。開立發票屬於外部 I/O，延遲與失敗模式都不受你控制；若放在同一個請求裡，容易造成逾時、對方重送，以及「回覆失敗但其實已開票」的混亂。

建議採用 Transactional Outbox 或等價的非同步佇列：

```python
# 虛擬碼：Webhook 只負責落地事件，不直接開票
def handle_payment_webhook(payload):
    verify_signature(payload)          # 失敗就拒絕，細節以官方文件為準
    order = load_order(payload.order_id)
    assert_paid_amount_matches(order, payload)

    with db.transaction():
        mark_order_paid_if_needed(order.id)
        db.execute(
            """
            INSERT INTO invoice_jobs (order_id, provider, custom_no, status)
            VALUES (%s, %s, %s, 'PENDING')
            ON CONFLICT (order_id) DO NOTHING
            """,
            (order.id, order.invoice_provider, order.id),
        )
        db.execute(
            """
            INSERT INTO outbox (topic, payload, created_at)
            VALUES ('invoice.issue', %s, now())
            """,
            ({"order_id": order.id},),
        )
    return ack_success()  # 回覆格式以金流官方文件為準
```

另有一個 dispatcher 讀 Outbox、投遞佇列；Worker 消費時再執行狀態機與開立 API。這樣即使佇列是「至少一次」，第二次消費也會在 `ISSUED` 或條件更新失敗時停住。若暫時沒有訊息佇列，用資料庫輪詢 `PENDING` 列也可以，但同樣要靠條件更新搶鎖，不可多個程序同時開同一張單。

## 呼叫逾時但實際已開立：用查詢 API 對帳

最容易重複開立的瞬間是：你送出開立請求後連線逾時。此時服務商可能已成功開立，也可能根本沒收到。正確做法是把該筆維持在 `ISSUING`，改呼叫服務商的查詢 API，用同一個自訂編號問「這張發票在不在」。

對帳時請遵守：

- 查詢鍵使用開立時的 `RelateNumber`（綠界）或 `MerchantOrderNo`（ezPay），不要改用新產生的單號。
- 查到已開立：把發票號碼、開立時間寫回，狀態改 `ISSUED`。
- 查到明確不存在，且已超過你設定的安全等待：才允許轉 `FAILED` 或安排重試。等待多久、查詢是否有最終一致性延遲，以各服務商官方文件最新版本為準。
- 查詢本身也失敗：繼續留在 `ISSUING`，交給排程稍後再查，不要為了「讓流程往下走」而重打開立。

```javascript
// Node.js 虛擬碼：逾時後先查再決定，禁止盲目重試開立
async function issueOrReconcile(job) {
  const claimed = await claimIssuing(job.orderId); // 條件更新
  if (!claimed) return;

  try {
    const result = await provider.issueInvoice({
      customNo: job.customNo, // RelateNumber 或 MerchantOrderNo
      orderId: job.orderId,
    });
    await markIssued(job.orderId, result.invoiceNo);
  } catch (err) {
    if (isTimeoutOrUnknown(err)) {
      const found = await provider.queryByCustomNo(job.customNo);
      if (found?.issued) {
        await markIssued(job.orderId, found.invoiceNo);
        return;
      }
      await keepIssuingForLaterReconcile(job.orderId, err);
      return;
    }
    const found = await provider.queryByCustomNo(job.customNo);
    if (found?.issued) {
      await markIssued(job.orderId, found.invoiceNo);
    } else {
      await markFailed(job.orderId, err);
    }
  }
}
```

排程可定期掃描長時間停在 `ISSUING` 的列，一律先查詢、後決策。這也是人工補單前應做的第一步：先對帳，確認服務商端沒有發票，再允許重試。

## 退款、作廢、折讓也要走狀態與冪等

開立防重只是前半段。退款流程若沒有狀態紀錄，很容易出現「發票還在、錢已退」或「作廢失敗又開了一張新發票」。實務上可把逆向流程也做成獨立狀態，例如 `ISSUED → VOIDING → VOIDED`，或 `ISSUED → ALLOWANCING → ALLOWANCED`，並為作廢、折讓請求各自保存冪等鍵。

處理原則：

- **全額取消且仍符合可作廢條件**：優先評估作廢。作廢請求重送時，先查詢該發票目前是否已作廢，再決定要不要再送。
- **部分退款**：通常不能只作廢整張發票，而應依退款品項與金額開立折讓。折讓單也要有自己的自訂編號或內部單號，避免同一筆部分退款折讓兩次。
- **跨期或已不符合作廢條件**：實務上常改開折讓處理，而不是強制作廢。可否作廢、跨期定義、折讓欄位必填項目，以財政部規範及各服務商官方文件最新版本為準。
- **狀態紀錄**：每一次作廢、折讓都寫入操作者、原因、對應退款單號、服務商回應原文與時間。客服補操作前先看這張軌跡。
- **退款 Webhook 同樣冪等**：退款成功通知也可能重送。先以退款單號 UNIQUE 去重，再決定要作廢或折讓。

不要在「退款成功」的同步回呼裡直接呼叫作廢 API 後就結束。與開立相同，先落地退款狀態與 Outbox，再由 Worker 執行；逾時則查詢發票或折讓狀態後再補正。

## 實務排錯清單

1. 同一訂單是否曾用過兩個不同的 `RelateNumber` 或 `MerchantOrderNo`？補單程式是否每次重產新號？
2. 發票主檔有沒有 `UNIQUE (order_id)`？只有應用層 if 判斷的話，並行 Webhook 仍會雙開。
3. Webhook 是否在回覆前同步呼叫開立 API？逾時後金流重送，是否又開了一次？
4. 開立逾時後，程式是直接重試開立，還是先用查詢 API 對帳？
5. 狀態是否允許從 `ISSUED` 被改回可開立？後台補單有沒有先查服務商？
6. 金流通知有沒有做簽章或檢查碼驗證？未驗證的重送與偽造請求都可能觸發開票。
7. 佇列是否至少一次投遞？Worker 是否在 ack 前就假設「做過了」？
8. 部分退款是否誤用作廢？跨期案件是否仍強制作廢而沒改折讓？
9. 日誌是否同時記下 `order_id`、自訂編號、發票號碼、狀態轉移與服務商回應？沒有這些欄位，對帳會非常痛苦。
10. 測試環境是否模擬過「通知重送兩次」「兩個 Worker 同時搶單」「開立 API 逾時但其實成功」？只測一次成功路徑不夠。

若回應內容看起來像亂碼或 JSON 被多包一層，可先用 [URL Encode／Decode 工具](/tools/url-encode-decode/) 與 [JSON 格式化工具](/tools/json-formatter/) 還原；懷疑是服務商業務錯誤時，再到 [API 錯誤代碼查詢](/tools/api-error-codes/) 對照說明。完整串接步驟可參考 [綠界電子發票 API 教學](/articles/ecpay-einvoice-api-tutorial/)、ezPay 電子發票 API 教學，以及 [自架站電子發票串接指南](/articles/self-hosted-site-einvoice-guide/)。

## 下一步：讓發票串接更省時間

把冪等鍵、唯一約束、狀態機與對帳查詢接上之後，剩下的時間多半花在核對封包與通知內容。你可以先到 [免費開發者工具首頁](/tools/) 使用 [金流 Webhook Payload 檢視器](/tools/webhook-inspector/) 檢查重送通知，再用綠界相關工具確認開立封包與加解密結果。若希望直接帶入已處理重複開立與狀態流轉的範例骨架，可詢問 Starter Kit 套件；網站目前以需求說明為主，請至 [串接服務](/services/) 頁面詢問。若你的金流、發票、退款與既有訂單系統需要一起改，也可透過同一頁的客製串接服務評估代串接與維護範圍，費用依需求報價。

本站文章僅供技術參考，不構成法律或稅務意見。
