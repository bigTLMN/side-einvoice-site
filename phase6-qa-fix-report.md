# Phase 6 — Windows 驗收修正（僅 QA）
日期：2026-12-17（台北）

## 輸入與結論
上一個候選版 HEAD `f0f9e7ec1b4fa886cd96a6f0974475f974976302`，tree `0bd12785b5fe348e3a288a967f380fb256e7bd6f`。擁有者提供的 Windows 驗收 ZIP / summary.json 表示 NEEDS FIX。原始 log 確認 p6qa 37 PASS / 30 FAIL（67），p4qa 44 PASS / 1 FAIL / 1 NOT_TESTED（46，原預期 48）；其他六支回歸 PASS。保留原證據，本次不重新定義其結果。

## 修正
1. p6qa TOC：原判定錯把 `#main` 當文章小標題。生成 HTML 的 `<main id="main">` 確實存在，且「回到頂端」是獨立 `.toc-top`。現在驗證 12 個 heading 對應順序、`data-toc`、目標唯一、位於正文且為 H2/H3，以及一個真實 MAIN 回頂連結。無忽略破損目標。
2. p6qa 程式碼：舊正規式要求 LF；用同一文章重現 LF 提取 js/python，CRLF 提取空陣列。這是 Windows 失敗的強烈候選原因，但收到的證據沒有保留 checkout 原始 MD bytes，不能斷言該機確為 CRLF。現 normalize CRLF 到 LF 後擷取且硬性要求恰好兩個非空、無重複範例。DOM 與 clipboard 比對只正規化平台換行，保留空白、縮排、額外換行和行號差異；驗證行號確實已開啟，複製前設定測試 sentinel，防止舊剪貼簿內容造成假 PASS。輸出長度與第一處差異位置。
3. p4qa：原 log 在第一個群組結果輸出前 `page.fill` 等待 30 秒逾時，因此沒有執行接下來三項結果（回報一個群組 FAIL，總數少兩筆）。從紀錄無法確定是系統攔截 Control+K 或其他互動問題。群組測試改以可見 header search 按鈕開啟；等待對話框可見與索引載入再 fill，附步驟與狀態診斷。獨立的鍵盤快捷鍵、focus、關閉、搜尋排序、展開和每章可搜尋之所有原斷言保留，失敗仍非零。預期 p4qa 48 筆，p6qa 67 筆不變。
4. 新增純函式檢查及自測，無修改產品搜尋函式、頁面、內容、工具、CSP 或 runner 的失敗閘門。

## 雲端可執行驗證
- `node qa/test_phase6_browser_checks.js`：23/23，包括原文 LF/CRLF、缺少或重複區塊、內容／行號／空白損壞、TOC 遺漏、錯誤與重複目標。
- 從實際生成 public HTML 擷取 TOC（12 heading + main）及兩個程式碼區塊：5/5（兩種來源換行 × 兩種語言 + TOC）。
- 使用現行 `static/app.js` 原始搜尋函式及實際索引作離線 Node VM 診斷：基準 37/37 章節、新版本 49/49 章節可搜尋；兩版本 4 個 ranking query 和「發票」文章分組/可展開結果均通過。這不是瀏覽器互動重跑。
- build check / build EXIT 0，修正前後全部 31 個 public 檔案 SHA-256 逐檔一致；Phase 6 public gate 46/46。
- 新文章 4/4、result parser 30/30、SEO self-test 26/26；JS 33 檔、Python 21 檔語法檢查 PASS。
- 重新嘗試 p6qa 瀏覽器啟動：本雲端 Chromium wrapper 的實際執行檔依舊不存在（子程序 EXIT 127，p6qa EXIT 1）；不得冒稱瀏覽器通過。

## 下一輪 Windows 驗收
使用新的 clean checkout、原本基準 9de8ef9 及全新證據路徑。先確保 Node / playwright-core 可用，執行 `node qa/test_phase6_browser_checks.js`（23/23）、build/check、Phase 6 public gate，再跑原 runner `python qa/run_phase6_browser.py --chrome ... --output ...`。特別檢查 p4qa：47 PASS + 1 code tabs NOT_TESTED、p6qa 67/67 PASS；若不符保存完整原始證據，其他六支重跑不得新增 FAIL。若 Firefox/WebKit 或 iPhone 尚未測，標明 NOT_TESTED；不得冒稱全瀏覽器通過。舊 Lighthouse 及 screenshot 僅作前版參考，不因本次 QA-only 即視為新 commit 的實測。
本次沒有改正式站、沒有部署、沒有開始 Phase 7。
**狀態：READY FOR WINDOWS RETEST；NOT READY TO DEPLOY。**
