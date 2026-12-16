# Phase 5A 交付報告：Developer Tools

查閱／驗收基準日：2026-03-16（本機）。正式站未部署。

## 1. Git Branch 與 Commit ID

| 項目 | 值 | 狀態 |
| --- | --- | --- |
| Branch | `feature/phase5a-developer-tools` | PASS |
| Base | `master` @ `2d2aab4` | PASS |
| Commit | `c5b4dafc0d84ad872f45bf925c9e383482307ae8`（短 SHA `c5b4daf`） | PASS |
| Push / Deploy | 未 push、未部署正式站、未動 `D:\side-einvoice-site` | PASS |

## 2. 修改檔案清單

### 新增
- `sitekit/toolkit.py` — 工具共用 HTML 元件
- `sitekit/toolpages.py` — CheckMacValue／AES 互動區塊
- `sitekit/tooldocs.py` — 工具首頁與可索引說明
- `static/tool-core.js` — 瀏覽器／Node 共用演算法（Web Crypto）
- `static/tool-ui.js` — DOM 互動（僅 textContent／createElement）
- `static/tools.css` — 工具頁樣式（僅 `/tools/` 載入）
- `qa/tool-core-test.js` — 核心演算法單元測試
- `qa/p5a_crosscheck.py` — Python／cryptography 交叉驗證
- `qa/p5aqa.js` — 瀏覽器功能／隱私／XSS／響應式驗收
- `qa/p5ashot.js` — 截圖腳本
- `phase5a-report.md` — 本報告

### 修改
- `site.json` — `tools` 兩項 live、`pages.tools`、`asset_version` → 8
- `build.py` — 工具頁產生、CSP、SEO／JSON-LD、搜尋索引、麵包屑、文章工具入口、Footer
- `serve.py` — `/tools` 路徑 CSP（含 `frame-ancestors`）
- `static/app.js` — 搜尋支援 `x=tool`，避免誤用 `a.h`
- `README.md` — 開發者工具說明
- `.gitignore` — `node_modules/`、`package-lock.json`
- `qa/p4qa.js`、`qa/p4fqa.js`、`qa/qa.js` — `CHROME` 環境變數、文章索引過濾、Windows CRLF 比對

### 產物（`D:\side-einvoice-phase5a-artifacts\`）
- `p5a-screenshots.zip`（約 7.3 MB，&lt; 25 MB）
- `p5a-shots/*.png`、`p5aqa.json`、`p4qa.json`、`p4fqa.json`
- `lighthouse-home.json`、`lighthouse-cmv.json`、`lighthouse-aes.json`

## 3. 工具功能摘要

| 路由 | 名稱 | 功能 |
| --- | --- | --- |
| `/tools/` | 開發者工具箱 | 已完成工具入口、隱私說明、分類、相關教學 |
| `/tools/ecpay-checkmacvalue/` | 綠界金流 CheckMacValue 計算器 | 計算／驗證；JSON／表格／表單；官方範例；逐步結果（含金鑰步驟預設遮蔽） |
| `/tools/ecpay-invoice-aes/` | 綠界電子發票 AES 加解密工具 | AES-128-CBC／PKCS7；百分比大寫／小寫；加密／解密；金鑰位元組計數 |

導覽：桌面與手機選單「開發者工具」、Footer 工具欄。文章雙向連結：CheckMacValue 教學 ↔ 計算器；電子發票教學 ↔ AES 工具。

## 4. 官方規格對照表

| 規格項目 | 官方 | 本工具 | 狀態 |
| --- | --- | --- | --- |
| CheckMacValue 產品範圍 | 全方位金流 AioCheckOut SHA-256（EncryptType=1） | 同左；不宣稱其他產品／MD5 | PASS |
| 排除 CheckMacValue | 是 | 是 | PASS |
| 參數排序 | 名稱 A→Z（不分大小寫） | 同左 | PASS |
| HashKey／HashIV 包覆 | 前 HashKey、後 HashIV | 同左 | PASS |
| URL Encode | .NET 編碼：空白→`+`；`-_.!*()` 不編碼 | `ecpayUrlEncode`（非 encodeURIComponent） | PASS |
| 雜湊 | 小寫後 SHA-256，再轉大寫 | SubtleCrypto.digest | PASS |
| AES | AES-128、CBC、PKCS7 | Web Crypto AES-CBC（不重複填充） | PASS |
| 發票 URL Encode | PHP urlencode；%XX 大小寫兩種向量 | `invoiceUrlEncode(upper\|lower)` 只改 % 十六進位 | PASS |
| 密文格式 | Base64 | 標準 Base64（拒 URL-safe） | PASS |

官方文件（查閱 2026-03-16）：
- https://developers.ecpay.com.tw/2902/
- https://developers.ecpay.com.tw/69867/
- https://developers.ecpay.com.tw/7958/
- https://developers.ecpay.com.tw/7896/

## 5. 官方測試向量驗證結果

| 向量 | 預期 | 結果 | 狀態 |
| --- | --- | --- | --- |
| CMV 官方範例（特店 3002607） | `6C51C9E6888DE861FD62FB1DD17029FC742634498FD813DC43D4243B5685B840` | 一致（unit + 瀏覽器 + Python） | PASS |
| AES 大寫 %XX | `uvI4yrErM37XNQkXGAgRgJAgHn2t72jahaMZzYhWL1HmvH4WV18VJDP2i9pTbC+tby5nxVExLLFyAkbjbS2Dvg==` | 一致 | PASS |
| AES 小寫 %XX | `ZD/z07UvdmL3aYz0tsVo+bFXF5VldNcns6ezyfea777KOmLiizrUNDYe+v1bh2QTT4AySf1NICgXxWXB6f7c6A==` | 一致 | PASS |
| AES 兩密文解密回原文 | `{"Name":"Test","ID":"A123456789"}` | 一致 | PASS |

命令：`node qa/tool-core-test.js` → ALL PASS；`BASE=… node qa/p5aqa.js` → FAIL=0。

## 6. 獨立實作交叉驗證結果

| 路徑 | 說明 | 狀態 |
| --- | --- | --- |
| Python `hashlib` + `urllib.parse.quote_plus(..., safe="-_.!*()")` | CMV 官方向量 | PASS |
| Python `cryptography` AES-128-CBC + PKCS7 | AES 大寫／小寫加解密與中文 round-trip | PASS |

命令：`python qa/p5a_crosscheck.py` → ALL PASS。

## 7. 資安及隱私測試報告

| 項目 | 結果 | 狀態 |
| --- | --- | --- |
| 運算僅 Web Crypto、無自寫 AES／SHA-256 | 是 | PASS |
| 計算後無含金鑰／交易資料的網路請求 | p5aqa 監控 | PASS |
| 不寫入 Cookie／localStorage／sessionStorage（主題除外） | 敏感標記未出現 | PASS |
| 金鑰預設 password、中間結果預設遮蔽 | 是 | PASS |
| 清除／離開／BFCache 返回清空 | 是 | PASS |
| 不安全 innerHTML 探針可偵測；工具輸出為文字節點 | 是 | PASS |
| 工具頁 CSP（meta + serve 標頭） | 已套用；`frame-ancestors` 僅 HTTP 標頭 | PASS |
| 工具 JS／CSS 不載入於首頁 | 是 | PASS |
| 實機 Safari | — | NOT_TESTED |
| Firefox／Playwright WebKit | 本機未安裝瀏覽器二進位 | NOT_TESTED |

## 8. 響應式測試報告

寬度 1920／1440／1280／1024／768／390／320 × 深淺色：無水平溢出、雙欄／單欄切換正確、無 console error（p5aqa E 組）。截圖見 artifacts ZIP。

| 瀏覽器 | 狀態 |
| --- | --- |
| Chrome（本機） | PASS |
| Firefox | NOT_TESTED（無 Playwright Firefox） |
| WebKit／實機 Safari | NOT_TESTED |

## 9. Phase 4 回歸測試結果

| 套件 | 結果 | 狀態 |
| --- | --- | --- |
| `python build.py --check` | CHECK OK | PASS |
| `python build.py` | BUILD OK | PASS |
| `node qa/p4fqa.js` | 55 PASS / 0 FAIL | PASS |
| `node qa/p4qa.js` | 39 PASS / 0 FAIL / 1 NOT_TESTED（code tabs，既有） | PASS |
| `qa/qa.js` 全套截圖迴圈 | 未完整跑完（耗時／OUT 為目錄結構）；核心回歸以 p4qa／p4fqa 為準 | PARTIAL |
| `p3qa.js` | 未重跑（Phase 3 視覺量測；P4 已涵蓋主要互動） | NOT_TESTED |

為讓 Windows 可跑既有腳本：`CHROME` 環境變數、文章索引排除 tool、剪貼簿／Markdown CRLF 正規化（不降低驗收標準）。

## 10. Lighthouse 效能報告

本機 `http://127.0.0.1:8802`（非正式站 CDN）：

| 頁面 | Performance | Accessibility | Best Practices | SEO | 狀態 |
| --- | --- | --- | --- | --- | --- |
| `/` | 66 | — | — | — | PASS（基準；工具腳本未載入） |
| `/tools/ecpay-checkmacvalue/` | 71 | 97 | 100 | 99 | PASS |
| `/tools/ecpay-invoice-aes/` | 72 | 96 | — | 99 | PASS |

原始 JSON：`D:\side-einvoice-phase5a-artifacts\lighthouse-*.json`。

## 11. SEO 檢查

| 項目 | 狀態 |
| --- | --- |
| 獨立 title／description／canonical／H1／麵包屑 | PASS |
| WebApplication + BreadcrumbList + FAQPage JSON-LD | PASS |
| sitemap 含 `/tools/` 與兩工具頁 | PASS |
| search.json 含工具（`x=tool`），搜尋 UI 分組「開發者工具」 | PASS |
| 可索引說明／FAQ／官方連結／相關文章 | PASS |
| 無簡體字（build 掃描） | PASS |
| 未加入「本文由 AI 協助生成」 | PASS |

## 12. 尚未解決問題

1. Firefox／WebKit／實機 Safari：本機缺瀏覽器二進位 → **NOT_TESTED**（依任務規定 Safari 一律 NOT_TESTED）。
2. `qa/qa.js` 全站大量截圖迴圈未當次完整執行 → **PARTIAL**；P4／P5A 專項已覆蓋。
3. Lighthouse Performance 受本機環境影響，非正式站數字；工具頁未拖累首頁腳本。
4. 正式站 `D:\side-einvoice-site` 的 8796 埠仍為既有服務；本階段驗收改用 **8802**，避免誤連正式複本。

## 13. 部署與回滾方案

**部署（待擁有者確認後）：**
1. 審查本分支 diff 與本報告。
2. 合併至正式站工作樹（或 cherry-pick），於正式站執行 `python build.py --check` 與 `python build.py`。
3. 以正式站既有流程發布 `public/`（勿在本複本直接對 tmfdesk.com 操作）。
4. 抽測 `/tools/`、兩工具頁、文章入口、搜尋「CheckMacValue」。

**回滾：**
1. 還原正式站至合併前 commit（Phase 4 Final `2d2aab4` 或合併前 SHA）。
2. 重新 `build.py` 並發布。
3. 工具頁為純靜態新增路徑，回滾後 `/tools/*` 自然 404，不影響既有文章 URL。

## 驗收總表（結案標準）

| 結案條件 | 狀態 |
| --- | --- |
| 兩個核心工具可實際操作 | PASS |
| 官方測試向量全部通過 | PASS |
| 獨立交叉驗證通過 | PASS |
| 敏感資料不外傳、不持久化 | PASS |
| 工具頁 SEO 完整 | PASS |
| 技術文章與工具雙向連結 | PASS |
| Phase 4 既有功能未被破壞（p4qa／p4fqa） | PASS |
| 無阻止部署的 P0（演算法／外洩／XSS） | PASS |

**結論：** Phase 5A 實作與驗收完成，可交由網站擁有者審查後再部署。未部署正式站。
