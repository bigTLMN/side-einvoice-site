---
title: 電商退貨退款時電子發票該「作廢」還是開「折讓單」？狀態機與實作設計
slug: taiwan-einvoice-allowance-void-flow
description: 整理台灣電商退貨退款時電子發票作廢與折讓的判斷原則、B2B 買受人確認注意事項，並提供發票狀態機、資料表設計、部分退款金額分攤方式，以及附單元測試的 Python 狀態機與累計折讓金額防護範例。
date: 2026-12-24
updated: 2026-12-24
tags: 電子發票作廢, 電子發票折讓, 折讓單, 退貨退款 發票, 發票狀態機, 部分退款
draft: false
---
電商系統串接電子發票後，最容易在售後流程出問題：客人退貨了，發票到底要「作廢」，還是要開「折讓單」？如果判斷錯了，輕則加值中心退件，重則帳務與申報資料對不起來，客服還要一張一張手動處理。

這篇先整理作廢與折讓的判斷原則，再從工程角度設計發票狀態機、資料表與累計折讓金額防護，最後提供一份附單元測試的 Python 範例。**作廢與折讓的適用條件、申報期限與 B2B 確認流程，涉及稅務申報規定，細節以財政部、所轄國稅局與你的會計師說明，以及加值中心官方最新公告為準。** 本文的判斷原則只作為系統設計的起點。

如果還沒處理過重複開立問題，可以先看同一系列的冪等設計文章；本文假設每張發票已經正確開立，重點放在開立之後的售後流程。

## 作廢與折讓：先看兩個問題

判斷一筆退款該怎麼處理發票，通常先問兩個問題：

1. **這張發票是否還在同一個申報期內，而且尚未申報？**
2. **這次是整張取消，還是只退一部分？**

### 原則一：同一申報期內的全額取消或開錯，通常用「作廢」

如果發票開立後，在同一申報期內發生整筆訂單取消、全額退款，或發票內容開錯需要重新開立，一般會採用「作廢」。作廢代表這張發票整張失效，如果是內容開錯，作廢後再重新開立正確的發票。

### 原則二：跨申報期、已申報，或部分退貨、部分退款，通常用「折讓」

以下情況通常不能直接作廢，而是開立「折讓證明單」（俗稱折讓單）：

- 退貨發生在發票所屬申報期之後，原發票已經申報。
- 客人只退一部分商品，或只退部分金額（例如扣除運費、補償部分價差）。
- 同一張發票分多次退貨，每次只退一部分。

台灣電子發票的營業稅申報以兩個月為一期，因此「跨期」的判斷要以發票日期所屬的期別為準，而不是單純看是否跨月。實際期限與例外情況，以財政部與會計師說明為準。

### 原則三：B2B 發票要留意買受人確認

開給公司、有買受人統一編號的 B2B 電子發票，買受人可能已將發票作為進項憑證。作廢或折讓時，加值中心或交換流程可能需要買受人確認，或有特定的傳送方式。系統設計上，B2B 的作廢與折讓應保留「等待對方確認」的中間狀態，不要在送出請求後就直接視為完成。確認方式與期限以加值中心與官方最新規定為準。

### 判斷表

| 情況 | 發票期別 | 退款範圍 | 常見處理方式 |
| --- | --- | --- | --- |
| 整筆取消、全額退款 | 同一申報期 | 全額 | 作廢 |
| 發票內容開錯（統編、金額、品項） | 同一申報期 | 整張 | 作廢後重新開立 |
| 整筆退貨、全額退款 | 已跨申報期或已申報 | 全額 | 全額折讓 |
| 部分商品退貨 | 不論是否同期 | 部分 | 部分折讓 |
| 部分金額退款（價差、補償） | 不論是否同期 | 部分 | 部分折讓 |
| 多次部分退貨 | 不論是否同期 | 累計不超過原發票金額 | 每次開立部分折讓 |

同一申報期內的部分退貨，實務上也可能有不同處理方式，請依會計師與加值中心建議決定。系統最好把判斷規則做成可設定的策略，而不是寫死在程式碼裡。

## 發票狀態機設計

把發票售後狀態獨立出來，可以避免「退款成功但發票沒處理」、「折讓重複送出」這類問題。建議狀態如下：

```mermaid
stateDiagram-v2
    [*] --> ISSUED: 開立成功
    ISSUED --> VOID_PENDING: 同期全額取消／開錯，送出作廢
    VOID_PENDING --> VOIDED: 作廢成功
    VOID_PENDING --> ISSUED: 作廢失敗，回到原狀態
    VOIDED --> REISSUE_REQUIRED: 內容開錯，需要重新開立
    REISSUE_REQUIRED --> ISSUED: 重新開立成功（新發票）
    ISSUED --> ALLOWANCE_PARTIAL: 部分退款，折讓成功
    ISSUED --> ALLOWANCE_FULL: 跨期全額退款，折讓成功
    ALLOWANCE_PARTIAL --> ALLOWANCE_PARTIAL: 再次部分折讓，累計未達全額
    ALLOWANCE_PARTIAL --> ALLOWANCE_FULL: 累計折讓等於原發票金額
    VOIDED --> [*]
    ALLOWANCE_FULL --> [*]
```

如果不使用 Mermaid，也可以用文字表示：

```text
ISSUED
  ├─ 同期全額取消／開錯 ─→ VOID_PENDING ─→ VOIDED
  │                                          └─ 需要重開 ─→ REISSUE_REQUIRED ─→ 新發票 ISSUED
  ├─ 部分退款 ───────────→ ALLOWANCE_PARTIAL ─┬─ 再次部分折讓 ─→ ALLOWANCE_PARTIAL
  │                                           └─ 累計達全額 ───→ ALLOWANCE_FULL
  └─ 跨期全額退款 ───────→ ALLOWANCE_FULL
```

幾個設計重點：

- **`VOID_PENDING` 是必要的中間狀態**：作廢請求送到加值中心後，可能逾時或等待 B2B 買受人確認。這段期間如果又收到退款事件，不應該再送一次作廢。
- **`ALLOWANCE_PARTIAL` 可以重複進入**：多次部分退貨會多次折讓，每次都要檢查累計金額。
- **`VOIDED` 與 `ALLOWANCE_FULL` 是終止狀態**：已作廢的發票不能再折讓；已全額折讓的發票不能再作廢或再折讓。
- **重新開立是新的一張發票**：`REISSUE_REQUIRED` 之後開立的是新發票，要用新的自訂編號，並與原發票建立關聯。

## 資料表設計

以下以關聯式資料庫的概念描述，欄位型別可依使用的資料庫調整。

### `invoices`：發票主檔

| 欄位 | 說明 |
| --- | --- |
| `id` | 主鍵 |
| `order_id` | 對應訂單 |
| `provider` | 加值中心，例如綠界、ezPay |
| `invoice_number` | 發票號碼 |
| `invoice_date` | 發票日期，用來判斷申報期 |
| `buyer_tax_id` | 買受人統一編號，B2C 可為空 |
| `total_amount` | 發票總金額（以整數元儲存） |
| `allowance_total` | 累計已折讓金額 |
| `status` | 狀態機目前狀態 |
| `replaces_invoice_id` | 重新開立時指向原發票 |
| `version` | 樂觀鎖版本號 |

### `invoice_allowances`：折讓紀錄

| 欄位 | 說明 |
| --- | --- |
| `id` | 主鍵 |
| `invoice_id` | 對應發票 |
| `refund_id` | 對應退款單 |
| `allowance_number` | 加值中心回傳的折讓單號 |
| `amount` | 本次折讓金額 |
| `status` | `PENDING`／`CONFIRMED`／`FAILED` |
| `idempotency_key` | 冪等鍵，唯一約束 |

### `invoice_events`：事件紀錄

| 欄位 | 說明 |
| --- | --- |
| `id` | 主鍵 |
| `invoice_id` | 對應發票 |
| `event_type` | 例如 `VOID_REQUESTED`、`VOID_CONFIRMED`、`ALLOWANCE_CONFIRMED` |
| `idempotency_key` | 冪等鍵，唯一約束 |
| `payload` | 請求與回應摘要（不含金鑰與完整個資） |
| `created_at` | 事件時間 |

### 累計折讓金額防護

最重要的限制是：**同一張發票的累計折讓金額，永遠不能超過原發票金額。** 建議同時在程式與資料庫兩層防護：

1. **冪等鍵唯一約束**：同一個退款單只能產生一筆折讓，重送時直接回傳既有結果。
2. **交易內鎖定發票資料列**：折讓前以 `SELECT ... FOR UPDATE` 鎖住該張發票，避免兩個退款同時通過檢查。
3. **條件更新**：更新累計金額時加上條件，例如 `UPDATE invoices SET allowance_total = allowance_total + :amount WHERE id = :id AND allowance_total + :amount <= total_amount`，影響筆數為 0 代表超過上限。

```sql
BEGIN;

SELECT id, total_amount, allowance_total, status
FROM invoices
WHERE id = :invoice_id
FOR UPDATE;

INSERT INTO invoice_allowances (invoice_id, refund_id, amount, status, idempotency_key)
VALUES (:invoice_id, :refund_id, :amount, 'PENDING', :idempotency_key);
-- idempotency_key 重複時，唯一約束會讓寫入失敗，改為回傳既有折讓結果

UPDATE invoices
SET allowance_total = allowance_total + :amount,
    status = CASE
        WHEN allowance_total + :amount = total_amount THEN 'ALLOWANCE_FULL'
        ELSE 'ALLOWANCE_PARTIAL'
    END
WHERE id = :invoice_id
  AND status IN ('ISSUED', 'ALLOWANCE_PARTIAL')
  AND allowance_total + :amount <= total_amount;

COMMIT;
```

正式呼叫加值中心之前先寫入 `PENDING`，成功後改為 `CONFIRMED`；如果加值中心拒絕，將該筆改為 `FAILED` 並把累計金額扣回。逾時時不要直接重送，先查詢折讓是否已經成立。

## 部分退款：運費與折扣怎麼算

部分退款最麻煩的是金額分攤。常見情況：

- **訂單有折扣**：例如滿千折百，退其中一件商品時，不能直接用原價退，要依折扣後的實際付款金額計算。
- **訂單有運費**：退貨時運費是否退還，依商店退貨政策決定；發票上的運費如果是獨立品項，折讓明細也要對應處理。
- **多次部分退貨**：最後一次退貨時，要把前面分攤產生的尾差補回來，確保全部退完時累計折讓剛好等於原發票金額。

建議做法是把折扣依各品項金額比例分攤到每個品項，金額一律用整數元計算，尾差放在最後一個品項或最後一次退款處理。以下範例示範依比例分攤折扣：

```python
def allocate_discount(line_amounts: list[int], discount: int) -> list[int]:
    """依品項金額比例分攤折扣，尾差放在最後一個品項。金額皆為整數元。"""
    if discount < 0 or discount > sum(line_amounts):
        raise ValueError("折扣金額不合理")
    subtotal = sum(line_amounts)
    if subtotal == 0:
        return [0 for _ in line_amounts]
    allocated = [amount * discount // subtotal for amount in line_amounts]
    allocated[-1] += discount - sum(allocated)
    return [amount - cut for amount, cut in zip(line_amounts, allocated)]


if __name__ == "__main__":
    # 三個品項 500、300、200，全單折扣 100
    net = allocate_discount([500, 300, 200], 100)
    print("折扣後各品項金額:", net)
    assert sum(net) == 900
    # 客人只退第 2 個品項時，折讓金額應為折扣後的 270，而不是原價 300
    assert net[1] == 270
```

折讓單上的銷售額與稅額如何拆分、運費是否列入，依加值中心欄位規格與會計處理原則為準。

## Python 狀態機與累計折讓防護範例

```python
from __future__ import annotations

import unittest
from dataclasses import dataclass, field
from datetime import date
from enum import Enum


class InvoiceStatus(str, Enum):
    ISSUED = "ISSUED"
    VOID_PENDING = "VOID_PENDING"
    VOIDED = "VOIDED"
    ALLOWANCE_PARTIAL = "ALLOWANCE_PARTIAL"
    ALLOWANCE_FULL = "ALLOWANCE_FULL"
    REISSUE_REQUIRED = "REISSUE_REQUIRED"


class InvoiceError(Exception):
    pass


def filing_period(d: date) -> tuple[int, int]:
    """台灣營業稅以兩個月為一期：1-2 月為第 1 期，3-4 月為第 2 期，以此類推。"""
    return (d.year, (d.month - 1) // 2)


@dataclass
class Allowance:
    refund_id: str
    amount: int
    status: str = "CONFIRMED"


@dataclass
class Invoice:
    invoice_number: str
    invoice_date: date
    total_amount: int
    is_b2b: bool = False
    status: InvoiceStatus = InvoiceStatus.ISSUED
    allowances: list[Allowance] = field(default_factory=list)
    processed_keys: dict[str, str] = field(default_factory=dict)

    @property
    def allowance_total(self) -> int:
        return sum(a.amount for a in self.allowances if a.status in ("PENDING", "CONFIRMED"))


def decide_action(invoice: Invoice, refund_amount: int, today: date, content_error: bool = False) -> str:
    """回傳 VOID 或 ALLOWANCE。規則可依會計師建議調整。"""
    if refund_amount <= 0:
        raise InvoiceError("退款金額必須大於 0")
    same_period = filing_period(invoice.invoice_date) == filing_period(today)
    full_refund = refund_amount == invoice.total_amount - invoice.allowance_total
    if same_period and (content_error or (full_refund and not invoice.allowances)):
        return "VOID"
    return "ALLOWANCE"


class InvoiceService:
    """簡化的記憶體版本；正式系統應在資料庫交易中鎖定發票資料列。"""

    def request_void(self, invoice: Invoice, refund_amount: int, today: date,
                     idempotency_key: str, content_error: bool = False) -> InvoiceStatus:
        if idempotency_key in invoice.processed_keys:
            return invoice.status
        if invoice.status != InvoiceStatus.ISSUED:
            raise InvoiceError(f"狀態 {invoice.status.value} 不可作廢")
        if decide_action(invoice, refund_amount, today, content_error) != "VOID":
            raise InvoiceError("此情況應開立折讓，不可作廢")
        invoice.status = InvoiceStatus.VOID_PENDING
        invoice.processed_keys[idempotency_key] = "VOID_REQUESTED"
        return invoice.status

    def confirm_void(self, invoice: Invoice, content_error: bool = False) -> InvoiceStatus:
        if invoice.status != InvoiceStatus.VOID_PENDING:
            raise InvoiceError("只有 VOID_PENDING 可以確認作廢")
        invoice.status = InvoiceStatus.REISSUE_REQUIRED if content_error else InvoiceStatus.VOIDED
        return invoice.status

    def reject_void(self, invoice: Invoice) -> InvoiceStatus:
        if invoice.status != InvoiceStatus.VOID_PENDING:
            raise InvoiceError("只有 VOID_PENDING 可以退回")
        invoice.status = InvoiceStatus.ISSUED
        return invoice.status

    def mark_reissued(self, invoice: Invoice) -> InvoiceStatus:
        if invoice.status != InvoiceStatus.REISSUE_REQUIRED:
            raise InvoiceError("只有 REISSUE_REQUIRED 可以標記已重開")
        invoice.status = InvoiceStatus.ISSUED
        return invoice.status

    def create_allowance(self, invoice: Invoice, refund_id: str, amount: int,
                         idempotency_key: str) -> Allowance:
        # 冪等：同一個鍵重送時回傳既有折讓
        if idempotency_key in invoice.processed_keys:
            existing = invoice.processed_keys[idempotency_key]
            for a in invoice.allowances:
                if a.refund_id == existing:
                    return a
            raise InvoiceError("冪等鍵已被其他操作使用")
        if invoice.status not in (InvoiceStatus.ISSUED, InvoiceStatus.ALLOWANCE_PARTIAL):
            raise InvoiceError(f"狀態 {invoice.status.value} 不可折讓")
        if amount <= 0:
            raise InvoiceError("折讓金額必須大於 0")
        if any(a.refund_id == refund_id for a in invoice.allowances):
            raise InvoiceError("同一退款單不可重複折讓")
        # 累計折讓防護
        if invoice.allowance_total + amount > invoice.total_amount:
            raise InvoiceError("累計折讓金額超過原發票金額")
        allowance = Allowance(refund_id=refund_id, amount=amount)
        invoice.allowances.append(allowance)
        invoice.processed_keys[idempotency_key] = refund_id
        invoice.status = (
            InvoiceStatus.ALLOWANCE_FULL
            if invoice.allowance_total == invoice.total_amount
            else InvoiceStatus.ALLOWANCE_PARTIAL
        )
        return allowance


class InvoiceFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.svc = InvoiceService()

    def test_same_period_full_refund_void(self):
        inv = Invoice("AB12345678", date(2026, 12, 3), 1000)
        self.assertEqual(decide_action(inv, 1000, date(2026, 12, 20)), "VOID")
        self.assertEqual(self.svc.request_void(inv, 1000, date(2026, 12, 20), "void-1"), InvoiceStatus.VOID_PENDING)
        self.assertEqual(self.svc.confirm_void(inv), InvoiceStatus.VOIDED)

    def test_cross_period_full_refund_uses_allowance(self):
        inv = Invoice("AB12345678", date(2026, 10, 30), 1000)
        # 10 月屬 9-10 月期，12 月屬 11-12 月期，已跨期
        self.assertEqual(decide_action(inv, 1000, date(2026, 12, 1)), "ALLOWANCE")
        with self.assertRaises(InvoiceError):
            self.svc.request_void(inv, 1000, date(2026, 12, 1), "void-x")
        self.svc.create_allowance(inv, "refund-1", 1000, "allow-1")
        self.assertEqual(inv.status, InvoiceStatus.ALLOWANCE_FULL)

    def test_november_and_december_are_same_period(self):
        inv = Invoice("AB12345678", date(2026, 11, 2), 1000)
        self.assertEqual(decide_action(inv, 1000, date(2026, 12, 24)), "VOID")

    def test_partial_refunds_accumulate_until_full(self):
        inv = Invoice("AB12345678", date(2026, 12, 3), 1000)
        self.svc.create_allowance(inv, "refund-1", 300, "allow-1")
        self.assertEqual(inv.status, InvoiceStatus.ALLOWANCE_PARTIAL)
        self.svc.create_allowance(inv, "refund-2", 200, "allow-2")
        self.assertEqual(inv.allowance_total, 500)
        self.svc.create_allowance(inv, "refund-3", 500, "allow-3")
        self.assertEqual(inv.status, InvoiceStatus.ALLOWANCE_FULL)
        self.assertEqual(inv.allowance_total, 1000)

    def test_cumulative_allowance_cannot_exceed_total(self):
        inv = Invoice("AB12345678", date(2026, 12, 3), 1000)
        self.svc.create_allowance(inv, "refund-1", 800, "allow-1")
        with self.assertRaises(InvoiceError):
            self.svc.create_allowance(inv, "refund-2", 201, "allow-2")
        self.assertEqual(inv.allowance_total, 800)
        self.assertEqual(inv.status, InvoiceStatus.ALLOWANCE_PARTIAL)

    def test_allowance_is_idempotent(self):
        inv = Invoice("AB12345678", date(2026, 12, 3), 1000)
        first = self.svc.create_allowance(inv, "refund-1", 300, "allow-1")
        again = self.svc.create_allowance(inv, "refund-1", 300, "allow-1")
        self.assertIs(first, again)
        self.assertEqual(inv.allowance_total, 300)
        self.assertEqual(len(inv.allowances), 1)

    def test_same_refund_with_different_key_rejected(self):
        inv = Invoice("AB12345678", date(2026, 12, 3), 1000)
        self.svc.create_allowance(inv, "refund-1", 300, "allow-1")
        with self.assertRaises(InvoiceError):
            self.svc.create_allowance(inv, "refund-1", 300, "allow-1-retry")

    def test_voided_invoice_cannot_be_allowed(self):
        inv = Invoice("AB12345678", date(2026, 12, 3), 1000)
        self.svc.request_void(inv, 1000, date(2026, 12, 5), "void-1")
        # 作廢處理中不可再折讓
        with self.assertRaises(InvoiceError):
            self.svc.create_allowance(inv, "refund-1", 100, "allow-1")
        self.svc.confirm_void(inv)
        with self.assertRaises(InvoiceError):
            self.svc.create_allowance(inv, "refund-2", 100, "allow-2")

    def test_void_failure_returns_to_issued(self):
        inv = Invoice("AB12345678", date(2026, 12, 3), 1000)
        self.svc.request_void(inv, 1000, date(2026, 12, 5), "void-1")
        self.assertEqual(self.svc.reject_void(inv), InvoiceStatus.ISSUED)

    def test_content_error_requires_reissue(self):
        inv = Invoice("AB12345678", date(2026, 12, 3), 1000, is_b2b=True)
        self.assertEqual(decide_action(inv, 1000, date(2026, 12, 5), content_error=True), "VOID")
        self.svc.request_void(inv, 1000, date(2026, 12, 5), "void-1", content_error=True)
        self.assertEqual(self.svc.confirm_void(inv, content_error=True), InvoiceStatus.REISSUE_REQUIRED)
        self.assertEqual(self.svc.mark_reissued(inv), InvoiceStatus.ISSUED)

    def test_partial_refund_after_allowance_cannot_void(self):
        inv = Invoice("AB12345678", date(2026, 12, 3), 1000)
        self.svc.create_allowance(inv, "refund-1", 400, "allow-1")
        self.assertEqual(decide_action(inv, 600, date(2026, 12, 5)), "ALLOWANCE")


if __name__ == "__main__":
    unittest.main(verbosity=2)
```

這份範例刻意把判斷規則 `decide_action` 與狀態轉換分開：稅務規則如果因為會計師建議而調整，只需要修改判斷函式，狀態機與金額防護不用重寫。

## 實務排錯清單

1. **先查發票目前狀態**：作廢或折讓前，先確認發票是否已作廢、已折讓或正在處理中。
2. **以發票日期判斷申報期**：兩個月為一期，跨月不一定跨期。
3. **部分退款一律走折讓流程**：除非會計師另有建議。
4. **B2B 保留等待確認狀態**：不要在送出後直接視為完成。
5. **累計折讓金額防護放在資料庫交易內**：鎖定資料列並使用條件更新。
6. **退款單與折讓單一一對應**：同一退款單不可產生兩張折讓單。
7. **逾時先查詢再重送**：避免重複作廢或重複折讓。
8. **折扣與運費的分攤規則寫清楚**：最後一次退款處理尾差。
9. **保留事件紀錄**：每次請求與回應都寫入 `invoice_events`，方便對帳與追查。
10. **稅務判斷以官方與會計師意見為準**：系統規則要能調整。

金流退款與發票處理的通知內容，可以用 [Webhook Payload 檢視器](/tools/webhook-inspector/) 保存原文，確認退款金額與時間。

## 下一步：讓發票與金流串接更省時間

退貨退款流程牽涉金流退款、發票作廢與折讓三件事，任何一段沒有做好冪等，都可能造成重複折讓或帳務不一致。你可以先用 [免費開發者工具](/tools/) 檢查通知內容、JSON 格式與錯誤訊息，把問題範圍縮小。

若希望把發票狀態機、作廢與折讓流程、冪等處理整理成可維護的專案骨架，可詢問 **Starter Kit 套件**。網站目前沒有 Starter Kit 專屬頁面，請到 [串接服務](/services/) 說明你的訂單與退貨流程。

若你的系統已經上線，退貨折讓流程需要重新設計，或需要和 ERP、會計系統對帳，也可以透過 [串接服務](/services/) 洽詢客製整合。

本站文章僅供技術參考，不構成法律或稅務意見。
