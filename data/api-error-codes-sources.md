# API Error Codes Research — Sources

Researched: 2026-12-16  
Output: `api-error-codes-research.json`

## Official entry points

| Provider | Entry URL | Access notes |
| --- | --- | --- |
| ECPay | https://developers.ecpay.com.tw/ | Public developer portal; used as primary index |
| NewebPay | https://www.newebpay.com/website/Page/content/download_api | API download area; **login/member download required** for latest PDFs — could not retrieve files directly from this page in this research pass |

## ECPay sources used (verified)

| URL | Document / section | Used for |
| --- | --- | --- |
| https://developers.ecpay.com.tw/9108/ | 交易訊息代碼一覽表 | AIO / payment business & transaction codes (10800001, 10100248, 51000xx…) |
| https://developers.ecpay.com.tw/9283/ | 站內付 2.0 附錄／交易狀態代碼表 | 10200141, 10200146, 10300023, 51000xx environment notes |
| https://developers.ecpay.com.tw/9232/ | ReturnURL／付款結果通知 | TransCode vs RtnCode; common card failure codes; 10300066 |
| https://support.ecpay.com.tw/31408/ | Support：【金流】常見交易失敗原因 | 10100058, 10100111, 10200141, 10300025 |
| https://www.ecpay.com.tw/Content/files/gw_p110.pdf | 全方位金流信用卡介接技術文件 gw_p110 V5.6.1 | RtnCode=1 success definition; CheckMacValue / 1\|OK notes |
| https://developers.ecpay.com.tw/7896/ | B2C 一般開立發票 | Issue RtnCode=1; TransCode; OpenAPI HTTP 400/500 |
| https://developers.ecpay.com.tw/15371/ | B2C 觸發開立發票 | 4000003 / 4000004 success codes |
| https://developers.ecpay.com.tw/64240/ | 電子發票錯誤代碼附錄 | 5070350, 1500047 + 字軌排查步驟 |
| https://developers.ecpay.com.tw/32089/ | 統一編號驗證 | 1200125, 2027000, 7, 9000001, 1 |
| https://developers.ecpay.com.tw/22544/ | Appendix / Error Codes (logistics, English) | 105000xx business errors |
| https://developers.ecpay.com.tw/7420/ | 物流狀態通知 | Common logistics **status** codes (2030, 2067, 3022…) |

## NewebPay sources used (verified)

| URL | Document / section | Used for |
| --- | --- | --- |
| https://firebasestorage.googleapis.com/v0/b/webfile-68.appspot.com/o/Newebpay_MPG_1.1.1.pdf?alt=media&token=ffdfbd95-a0e5-4ddc-9edf-7de8fc49e73f | MPG 技術串接手冊 **MPG_1.1.1**（程式版本 1.6）公開可取得副本 | Status=SUCCESS; Chapter 11 error table (MPG01xxx–MPG05xxx) |
| https://t22006.design601.luck.tw/files/shares/effect/____________Newebpay_MPG_____________MPG_1_0_5.pdf | Older MPG_1.0.5 public copy | Cross-check earlier error table wording |
| https://www.newebpay.com/info/news/news_detail?post_data=d6083b461ab72d77b952cd512c86955569589b49911d73f17ddf4d15b37e8bf7 | 藍新服務公告 | Confirms MPG05005 added in MPG doc update |

## Could not verify / blockers

1. **綠界完整交易狀態代碼表**：官方明確導向「廠商後台 → 系統設定 → 交易狀態代碼查詢」；公開頁僅範例代碼，無法匯出完整表。
2. **綠界 B2C 電子發票完整錯誤代碼**：官方導向「廠商後台 → 電子發票 → 系統設定 → 錯誤代碼查詢」；公開附錄僅字軌相關範例。
3. **綠界完整物流貨態代碼檔**：/7440/、/10200/ 指向後台查詢或下載檔；本次僅收錄 /7420/ 常用狀態表。物流業務錯誤公開英文明細見 /22544/，中文完整對照未在無需登入路徑取得。
4. **藍新官方最新 MPG PDF**：`download_api` 頁無法匿名下載；採用公開可取得的 MPG_1.1.1 副本並註明版本。正式環境應以會員區最新版覆核。
5. **非官方彙整**（例如第三方 skill／GitHub 參考表）僅作線索，**未**作為代碼來源寫入 JSON。

## Quality rules applied

- Unique key = `provider + product + api_scope + code`
- Separated `http_status` / `transport` / `transaction_status` / `logistics_status` / `business_error` / `tax_id_verification`
- `official_message` kept distinct from `explanation_zh_tw`
- Steps prefixed with「（建議）」when not copied from official step lists
- Traditional Chinese (Taiwan) for site-facing explanation and troubleshooting text
