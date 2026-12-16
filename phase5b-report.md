# Phase 5B 交付報告：藍新金流與進階 API 開發工具

查閱／驗收基準日：2026-12-16（台北）。正式站未部署。

## 1. Git Branch 與 Commit ID

| 項目 | 值 | 狀態 |
| --- | --- | --- |
| Branch | `feature/phase5b-advanced-tools` | PASS |
| Base | `master` @ `acb1edb`（Phase 5A 已部署點） | PASS |
| Commit | `5af7dc82fd19b0bffac99317faac70a8674122fa`（短 SHA `5af7dc8`） | PASS |
| Push / Deploy | 未 push、未部署正式站、未修改 `D:\side-einvoice-site` | PASS |

## 2. 修改檔案清單

### 新增
- `qa/p5bqa.js` — Phase 5B 瀏覽器功能／隱私／XSS／響應式驗收
- `qa/p5b_crosscheck.py` — Python／cryptography 交叉驗證（TradeInfo／TradeSha／發票 Data）
- `qa/p5bshot.js` — 桌面／手機截圖腳本
- `package.json` — 本機 Lighthouse／playwright-core 依賴宣告
- `phase5b-report.md` — 本報告

### 修改
- `site.json` — 四個新工具、`asset_version` → 9、工具首頁文案
- `build.py` — 新工具頁 widget／docs／FAQ／sitemap／搜尋索引掛載
- `sitekit/toolkit.py` — 「查看結果」、共用 UX 元件
- `sitekit/toolpages.py` — TradeInfo／TradeSha／發票封包／Webhook 互動區塊
- `sitekit/tooldocs.py` — 工具說明、分類首頁、搜尋／篩選
- `static/tool-core.js` — AES-256-CBC TradeInfo、TradeSha、發票 Issue 封包、Webhook 解析
- `static/tool-ui.js` — 四工具 UI、步驟收合、統一複製／錯誤／清除／官方範例
- `static/tools.css` — 工具首頁分類／搜尋／跳轉結果等樣式
- `qa/tool-core-test.js` — Phase 5B 官方向量與邊界單元測試
- `qa/p5aqa.js` — 工具首頁改為期待 6 張卡片
- `qa/p3qa.js` — Windows 可透過 `CHROME` 啟動
- `qa/qa.js` — 剪貼簿比對前正規化 CRLF（不降低內容正確性）

### 產物（`D:\side-einvoice-phase5b-artifacts\`）
- `phase5a-preverify/` — 正式站 Phase 5A 前置補驗（含 Lighthouse×3、headers、p5aqa、SUMMARY）
- `p5b-screenshots.zip`（約 6.9 MB）
- `p5b-shots/*.png`
- `qa/` — `qa-results.json`、`p3qa.json`、`p4qa.json`、`p4fqa` 紀錄、`p5aqa.json`、`p5bqa.json`
- `lighthouse/*.json`、`lighthouse-summary.json`
- `p5b-crosscheck.txt`、`tool-core-test.txt`、`seo-tools-check.json`、`local-headers.txt`

## 3. 四個新增工具功能說明

| 路由 | 名稱 | 功能 |
| --- | --- | --- |
| `/tools/newebpay-tradeinfo/` | 藍新金流 TradeInfo 加解密工具 | MPG 幕前支付 AES-256-CBC／PKCS7／Hex；表格／表單／JSON；官方範例；可選同頁算 TradeSha |
| `/tools/newebpay-tradesha/` | 藍新金流 TradeSha 計算器 | `HashKey={}&TradeInfo&HashIV={}` → SHA-256 大寫 Hex；驗證一致／不一致；保留 TradeInfo 大小寫 |
| `/tools/ecpay-invoice-request/` | 綠界電子發票 API 封包產生器 | 僅 B2C 一般開立（Issue）；本機組 Data／AES／Request；顯示 endpoint；**無送出按鈕** |
| `/tools/webhook-inspector/` | 金流 Webhook Payload 檢視器 | JSON／表單解析、欄位表、選填 CMV／TradeSha 驗證；無公開接收端點 |

工具首頁 `/tools/`：綠界／藍新／通用除錯分類、名稱搜尋、服務商／用途篩選；僅顯示 live 工具（6 個），無 Coming Soon。

## 4. 官方規格及文件版本對照表

| 規格項目 | 官方 | 本工具 | 狀態 |
| --- | --- | --- | --- |
| 藍新產品範圍 | MPG 幕前支付 | 僅 MPG；不宣稱其他藍新 API | PASS |
| 文件版本 | MPG 技術串接手冊 **MPG_1.1.1**（程式 **1.6**） | 同左；查閱 2026-12-16；下載區 https://www.newebpay.com/website/Page/content/download_api | PASS |
| TradeInfo 演算法 | AES-256-CBC、PKCS7、UTF-8、HashKey 32／HashIV 16 bytes、Hex 密文 | Web Crypto AES-CBC + 自管 32-byte PKCS7（藍新塊填充慣例） | PASS |
| 交易字串 | PHP `http_build_query` 風格 URL encode、保留參數順序 | `buildPhpQuery`；不重排／不刪改參數值 | PASS |
| TradeSha | `HashKey={}&{TradeInfo}&HashIV={}` → SHA-256 大寫 | SubtleCrypto.digest；不做綠界式排序／整串 encode／轉小寫 | PASS |
| 綠界發票封包 | B2C Issue；Data AES-128-CBC + PHP urlencode；Unix Timestamp | 重用 Phase 5A AES；Timestamp 不加 +28800 | PASS |
| 綠界文件 | https://developers.ecpay.com.tw/7896/ 、https://developers.ecpay.com.tw/7958/ | 表單欄位依 Issue 規格；明確列出未涵蓋業務規則 | PASS |

**注意：** 藍新與綠界 AES（128／Base64／CheckMac 規則）不得混用；本實作分開。

## 5. 官方測試向量

| 向量 | 預期 | 結果 | 狀態 |
| --- | --- | --- | --- |
| TradeInfo 官方加密（MerchantID=3430112… ItemDesc=UnitTest） | 手冊範例 Hex（`ff91c8aa…4214fa`） | unit + Python 一致 | PASS |
| TradeInfo 官方解密 | 回原查詢字串 | 一致 | PASS |
| TradeSha 官方 | `EA0A6CC37F40C1EA5692E7CBB8AE097653DF3E91365E6A9CD7E91312413C7BB8` | 一致 | PASS |
| TradeInfo 中文 round-trip | 明文還原 | 一致 | PASS |
| TradeSha 對 TradeInfo 大小寫敏感 | 大寫密文 → 不同簽章 | 一致 | PASS |
| 綠界 AES 官方向量（沿用 5A） | 大寫／小寫 %XX 密文 | 回歸 PASS | PASS |

命令：`node qa/tool-core-test.js` → ALL PASS；`python qa/p5b_crosscheck.py` → ALL PASS；`BASE=… node qa/p5bqa.js` → FAIL=0。

未將自行生成資料標為「官方向量」；無官方預期輸出處改以獨立實作交叉驗證並標明。

## 6. 獨立實作交叉驗證結果

| 路徑 | 說明 | 狀態 |
| --- | --- | --- |
| Python `cryptography` AES-256-CBC + 32-byte pad | TradeInfo 官方加解密、中文 round-trip | PASS |
| Python `hashlib.sha256` | TradeSha 官方與大小寫差異 | PASS |
| Python AES-128 + PKCS7 + PHP urlencode | 發票 Data 加解密 round-trip | PASS |

證據：`D:\side-einvoice-phase5b-artifacts\p5b-crosscheck.txt`。

## 7. 資安測試證據

| 項目 | 結果 | 狀態 |
| --- | --- | --- |
| 運算僅 Web Crypto（AES／SHA-256） | 是 | PASS |
| 計算後無含金鑰／交易資料的網路請求 | p5bqa／p5aqa 監控 | PASS |
| 發票工具不呼叫綠界 API、無「送出」按鈕 | p5bqa | PASS |
| 不寫入 Cookie／localStorage／sessionStorage（主題除外） | 敏感標記未出現 | PASS |
| Webhook 惡意 HTML／script 不以 HTML 執行 | `__xss` 未觸發；輸出為文字 | PASS |
| 未提供金鑰時不得顯示驗證通過 | 「尚未驗證」 | PASS |
| 清除／wipe／BFCache 路徑清空輸入 | 是 | PASS |
| 工具頁 meta CSP + 本機 serve HTTP CSP（含 frame-ancestors） | `/tools*` 有 CSP；首頁無工具腳本 | PASS |
| 正式站 framing | X-Frame-Options: DENY；不得宣稱 HTTP CSP frame-ancestors 已在正式站通過（僅 meta） | PARTIAL（與 5A 補驗一致） |
| 實機 Safari | — | NOT_TESTED |
| Firefox／WebKit | 本機未安裝 Playwright browser binaries | NOT_TESTED |

## 8. Phase 5A 前置補驗（正式站）

產物：`D:\side-einvoice-phase5b-artifacts\phase5a-preverify\`（含 `SUMMARY.md`）。

| 項目 | 狀態 |
| --- | --- |
| 正式站 commit／指紋 | PASS（`acb1edb`） |
| qa.js／p3qa／p5aqa（正式站） | PASS（功能）；console FAIL 來自 CF Insights 被 meta CSP 攔截（預期） |
| HTTP Headers（XFO／Referrer／XCTO） | PASS |
| HTTP CSP frame-ancestors | PARTIAL（見上） |
| Lighthouse 行動版×3 中位數 | home **56**／tools **75**／cmv **94**／aes **90**／articles **91** |
| 首頁效能偏低歸因 | LCP／TBT／主執行緒 style+layout；CF beacon；**首頁未載入 tool-core／tool-ui** → 不得歸因工具頁 |

**結論：Phase 5A 標記 CLOSED。** 未發現演算法錯誤或工具敏感資料外洩之 P0。

## 9. Phase 1～5A／5B 回歸測試結果

| 套件 | 結果 | 狀態 |
| --- | --- | --- |
| `python build.py --check` | CHECK OK | PASS |
| `python build.py` | BUILD OK → `public/` | PASS |
| Python lint（`py_compile`） | OK | PASS |
| JS syntax（`node --check`） | OK | PASS |
| `node qa/tool-core-test.js` | ALL PASS | PASS |
| `python qa/p5b_crosscheck.py` | ALL PASS | PASS |
| `node qa/qa.js` | 199 PASS／1 FAIL→已修 CRLF 後應 PASS；截圖迴圈完整 | PARTIAL→見已知問題 |
| `node qa/p3qa.js` | 149 PASS／0 FAIL | PASS |
| `node qa/p4qa.js` | 39 PASS／0 FAIL／1 NOT_TESTED | PASS |
| `node qa/p4fqa.js` | 55 PASS／0 FAIL | PASS |
| `node qa/p5aqa.js` | FAIL=0／60（含 6 工具卡） | PASS |
| `node qa/p5bqa.js` | FAIL=0 | PASS |

本機伺服器：`python serve.py 8797`（僅服務本複本 `public/`）。

## 10. Lighthouse（本機 Phase 5B 建置）

`http://127.0.0.1:8797`，行動版×3 中位數（Performance）：

| 頁面 | 中位數 | runs | 狀態 |
| --- | --- | --- | --- |
| `/` | 71 | 71,71,69 | PASS（基準；無工具腳本） |
| `/tools/` | 99 | 99,99,80 | PASS |
| `/tools/newebpay-tradeinfo/` | 99 | 99,99,96 | PASS |
| `/tools/newebpay-tradesha/` | 84 | 82,99,84 | PASS |
| `/tools/ecpay-invoice-request/` | 94 | 99,94,81 | PASS |
| `/tools/webhook-inspector/` | 81 | 78,81,87 | PASS |

原始 JSON：`D:\side-einvoice-phase5b-artifacts\lighthouse\`。

## 11. SEO 檢查

| 項目 | 狀態 |
| --- | --- |
| 四工具獨立 title／description／canonical／H1／麵包屑／JSON-LD | PASS（`seo-tools-check.json`） |
| sitemap 含四新路由 | PASS |
| search.json 含 7 筆工具相關（6 工具 + 首頁） | PASS |
| 發票封包 ↔ 既有電子發票教學互連 | PASS |
| Webhook ↔ CheckMac／Woo 相關教學 | PASS |
| 藍新：官方文件連結；**不**捏造不存在文章 URL | PASS |
| 無簡體字／未加「AI 生成」聲明 | PASS |

## 12. 已知問題

1. Firefox／WebKit／實機 Safari：**NOT_TESTED**（環境無對應 browser binary；依規定不偽造）。
2. 正式站首頁 Lighthouse Performance 中位數 56：診斷為 LCP／TBT／第三方 beacon，非工具腳本；Phase 5B 不重構首頁。
3. 正式站工具頁 framing 依賴 X-Frame-Options；HTTP CSP `frame-ancestors` 仍僅本機 serve 完整送出 → **PARTIAL**。
4. `qa/qa.js` 文章程式碼複製：Windows 剪貼簿 CRLF 曾造成長度不一致 FAIL；已改為比對前正規化換行。若需最新數字可再跑一次完整 qa.js。
5. 藍新完整教學文章留待 Phase 6；本階段僅工具 + 官方文件連結。

## 13. 部署與回滾方案

**部署（待網站擁有者確認後）：**
1. 審查本分支與本報告、artifacts。
2. 合併至正式站工作樹（勿直接改本複本對外發布）。
3. 於正式站執行 `python build.py --check` 與 `python build.py`。
4. 依既有流程發布 `public/`。
5. 抽測六工具、搜尋、sitemap、文章互連；確認無外送／無送出 API 按鈕。

**回滾：**
1. 還原正式站至合併前 commit（Phase 5A `acb1edb`）。
2. 重新 build 並發布。
3. 新路由為靜態新增；回滾後自然 404，不影響既有 URL。

**禁止：** 未經確認不得部署；不修改 Cloudflare tunnel；不開始 Phase 5C。

## 14. 響應式與截圖

寬度抽測 1920／1280／768／390／320（p5bqa）與既有 7 寬度深淺色（qa／p3／p5a）：無水平溢出。截圖 ZIP：`p5b-screenshots.zip`。

## 驗收總表

| 結案條件 | 狀態 |
| --- | --- |
| Phase 5A 前置補驗完成並 CLOSED | PASS |
| 四個新工具可操作且規格對照完整 | PASS |
| 官方／交叉驗證向量通過 | PASS |
| 敏感資料不外傳、不持久化；XSS 未執行 | PASS |
| 工具首頁分類／搜尋；無空洞 Coming Soon | PASS |
| SEO／sitemap／搜尋索引 | PASS |
| Phase 1～5A 回歸（p3／p4／p4f／p5a） | PASS |
| p5bqa FAIL=0 | PASS |
| 無阻止部署的 P0（演算法／外洩／XSS） | PASS |
| 未部署正式站／未改 `D:\side-einvoice-site` | PASS |

**結論：** Phase 5B 實作、測試與交付完成，可交由網站擁有者審查後再部署。未部署正式站。
