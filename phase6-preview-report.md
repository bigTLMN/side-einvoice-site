# Phase 6 — 藍新 MPG 教學（雲端靜態驗收完成，瀏覽器驗收未完成）

基準：正式站 Phase 5C `9de8ef983c1b78bc46a9c55cd2ef65c2f221d68f`，tree `5debd9cd6d6608c4b226fb7ea6a4be5063e2b7d0`。
本分支不得直接部署，未更動正式站、master、8796、tunnel 或 Cloudflare 設定。

## 內容
- 新增 `/articles/newebpay-mpg-tutorial/`：幕前付款、環境／參數、TradeInfo／TradeSha、NotifyURL、冪等處理與上線檢查。
- 使用擁有者提供 NDNF-1.2.6（2026-10-01，101 頁），核對 §3.1–3.2、§4.1.1–4.1.4、§4.2.1–4.2.3、§6。請求欄位表 Version=2.3，部分官方加密向量仍為 2.0，本文以欄位表為現行請求依據；明確限制 EncryptType=0/CBC，非 GCM。
- 文件 SHA-256: `e6c9e2ebba00bb492762b4789ca77aab77a5039b83be2c40cc0bd7cb9dbad376`，吻合擁有者提供雜湊前後碼；未自行重新自官網下載比對，原始下載網址未留存。
- Node.js 與 Python 實際文章程式碼對照手冊官方 CBC 加解密與 SHA 向量，包含合成資料跨語言比較、輸入防護、PKCS7 16-byte 邊界、不正確簽章等負向案例。
- 保留既有 MPG_1.1.1／32-byte 工具實作及警告，雙向串連兩個藍新工具與新教學；不聲稱工具與新版全面相容。
- 無支付沙盒、真實金流或金鑰；PDF 和離線 wheel 不加入 repo。

## 雲端驗收（2026-12-17）
- Python 3.12.16；使用提供 wheel ZIP（SHA-256 `f27ce7d3c3b554c65550f306472be82908de0e244f51a769c6d7b6575f125dc7`）離線安裝 Markdown 3.9、BeautifulSoup 4.15.0、soupsieve 2.8.4、typing_extensions 4.16.0。cryptography 50.0.0 為環境既有套件。
- Phase 5C 基準與本分支均 `build.py --check`、`build.py` EXIT 0。
- `qa/check_phase6_public.py OLD_PUBLIC NEW_PUBLIC`：46 PASS，EXIT 0。唯一新增文章／sitemap URL／RSS 項目，既有頁面 SEO、四篇正文、靜態資產（搜尋 JSON 預期增加文章）保留；新文 canonical、TechArticle、TOC、內外連結、反向工具連結、搜尋索引檢查通過。
- 本機隔離 HTTP 18820：19 個 sitemap URL HTTP 200、自身 canonical、重要標頭與工具 CSP，以及不存在的 URL 404，20/20 PASS；預覽已關閉。
- `qa/test_phase6_article.py` 4/4 test methods PASS；生成 HTML 中 Node.js、Python 兩個 code block 文字與 Markdown 範例一致；文件向量逐字核對。
- `qa/test_seo_diff_phase5c.py` 26/26、`qa/test_regression_result.py` 30/30、`qa/test_validate_api_error_codes.py` 6/6。
- `qa/validate_api_error_codes.py` 68 筆、唯一鍵 68；`tool-core-test.js` 42 PASS、`padding-boundary-test.js` 6 PASS、`ndnf-padding-compat-test.js` 6 PASS、Python p5a 6 PASS、Python p5b 8 PASS；皆 EXIT 0。
- 語法：31 個追蹤中的 JS 檔（node --check）、21 個 Python 檔（AST parse）全數通過。
- 舊 qa 文章篩選預期從 2 篇更新為明確 3 篇金流文章 URL；p4qa 遍歷五篇並以固定 CheckMacValue URL 做語言跳轉檢查。無排除失敗或放寬安全判定。

## 瀏覽器阻塞／Windows 驗收
- 雲端有 Playwright，但 Chromium wrapper 的實際執行檔不存在，瀏覽器子程序 EXIT 127、p6qa 腳本 EXIT 1（僅記錄啟動失敗）；沒有瀏覽器結果，七支既有瀏覽器回歸與 p6qa 均 NOT_TESTED。沒有視覺截圖、Lighthouse、實機 iPhone Safari、Firefox 或 WebKit 新證據。不要將靜態測試誤作實際瀏覽器 PASS。
- 新增 `qa/p6qa.js`：1440/390/320 × 淺深色（檢查實際 theme）、版面、TOC、行動版 drawer、兩語言程式碼顯示與複製、console、全文搜尋、工具連回文章／CSP、截圖輸出。預期 67 項。
- 新增 `qa/run_phase6_browser.py`：隔離 18820，依序跑原七支及新增 p6qa；以既有嚴格 result parser 同時檢查 log、exit、JSON 與完整筆數，保存 HEAD/tree 和證據，結束關閉自己的服務。runner 語法已檢查，完整瀏覽器流程未執行。
- Windows 從最終 clean checkout 先 `python build.py --check`、`python build.py`，與 9de8ef9 生成物跑 `python qa/check_phase6_public.py OLD_PUBLIC NEW_PUBLIC`，再執行 `python qa/run_phase6_browser.py --chrome "C:\Program Files\Google\Chrome\Application\chrome.exe" --output "D:\phase6-browser-acceptance"`（實際 Chrome 位置與全新證據目錄依機器調整）。執行前需 repo 依賴與 Chrome 可用。
- 保留歷來標記的實機 Safari／code tabs NOT_TESTED；Firefox/WebKit 只測部分流程時標 PARTIAL，若完全未測標 NOT_TESTED。p6qa 必須 67/67 PASS，既有測試若出現新增失敗或未知未測項目要如實交回審查，不自動部署。

## Phase 7 待辦（不在本次變更）
依 2026-12-16 流量研究報告：先核對現況索引／Search Console、規劃有獨立 canonical 的實質分類頁、首頁搜尋意圖標題、結構化資料、分享預覽、優先文章選題。保留 Phase 5C 工具與服務頁 RUM 排除。本階段不變更服務報價、提交索引或對外發文。

**判定：READY FOR WINDOWS BROWSER ACCEPTANCE — NOT READY TO DEPLOY；Phase 7 未開始。**
