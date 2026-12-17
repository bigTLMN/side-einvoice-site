# Phase 6 — 藍新 MPG 教學（開發預覽，尚未驗收）

基準：正式站 Phase 5C 9de8ef983c1b78bc46a9c55cd2ef65c2f221d68f，tree 5debd9cd6d6608c4b226fb7ea6a4be5063e2b7d0。
本分支不得直接部署，正式站與 Cloudflare 設定未變。

## 內容範圍
- 新增 /articles/newebpay-mpg-tutorial/：付款流程、環境、TradeInfo／TradeSha、NotifyURL、冪等處理、上線檢查。
- Node.js 與 Python 實際教學程式碼離線對照 Phase 5C 已稽核的 NDNF 向量；包含負向驗證、16-byte 填充邊界及跨語言合成資料比對。
- 保留現有 MPG_1.1.1／32-byte 工具實作與警告，不聲稱新版工具相容。
- 加入兩個工具的反向教學連結、現有學習路徑與本篇你將學會，保留既有頁面網址與前端資產。
- 目前以可讀取的官方 NDNF-1.1.6 PDF 作欄位與流程參考；官方現列 NDNF-1.2.6，但本雲端未取得其全文，需待文件到手逐欄驗證後才可發布。截至此版本，並未執行任何支付交易。

## 驗收狀態
- `python qa/test_phase6_article.py`: 4/4 test methods PASS（2026-12-17 雲端，含兩種語言實際範例）。
- `node qa/tool-core-test.js`: ALL PASS。
- `node qa/ndnf-padding-compat-test.js`: TOTAL FAIL 0。
- `python qa/p5b_crosscheck.py`: ALL PASS。
- `python build.py --check`: BLOCKED，缺 Python Markdown。
- `qa/check_phase6_public.py`: 語法檢查通過，完整生成物驗收尚未執行（缺 Markdown、BeautifulSoup 與實際 public 產物）。
- Chromium/Playwright/Windows 最終回歸尚未執行。不以程式碼單元測試取代頁面驗收。

## 下一個驗收閘門
1. 取得 NDNF-1.2.6 官方 PDF，核對欄位、付款網址、交易版本、通知解析及填充規格，修正文章版本聲明。
2. 在獨立環境安裝 Markdown/BeautifulSoup 依賴，分別建置乾淨 9de8ef9 和本分支。
3. 執行 `python qa/check_phase6_public.py OLD_PUBLIC NEW_PUBLIC`，要求 sitemap/RSS 精確僅增加該新文章，舊 SEO、文章正文及資產保留，驗證工具間雙向連結與搜尋索引。
4. 執行七支既有瀏覽器回歸，加上新教學頁桌面／行動／淺深色及搜尋、TOC、程式碼複製、回到工具驗收。不得用 Phase 5C 專用三工具 sitemap allowlist 判定本次新增文章，也不修改其原判定。
5. 若上述條件通過，才提出部署申請。實際支付沙盒交易另列未執行，禁止使用真實金鑰或建立正式交易。

## Phase 7 待辦（不在本次變更）
依 2026-12-16 流量研究報告：先核對現況索引／Search Console、規劃具有獨立 canonical 的實質分類頁、首頁搜尋意圖標題、結構化資料、分享預覽、優先文章選題（綠界完整串接、測試環境、物流等）。保留 Phase 5C 工具與服務頁 RUM 排除。此階段不直接變更服務報價、提交索引或對外發文，待擁有者另外核准。
