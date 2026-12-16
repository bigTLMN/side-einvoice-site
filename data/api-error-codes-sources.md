# API Error Codes Research — Sources

Researched: 2026-12-16  
Output: `api-error-codes.json`（本檔為內部研究筆記，**不會**被 build 發佈到 public/；build.py 僅白名單複製 `api-error-codes.json`）

## Source policy (owner decision)

- `source_url` 只允許服務商自家官方網域：綠界 `*.ecpay.com.tw`；藍新僅 `newebpay.com`／`www.newebpay.com`。
- 不採用 appspot／firebasestorage／luck.tw 等第三方或非官方網域的文件副本；`qa/validate_api_error_codes.py` 會擋下。
- 無法對應到官方網址的代碼一律不收錄。藍新逐碼對照見 artifacts 的 `logs/newebpay-source-audit.md`。

## Official entry points

| Provider | Entry URL | Access notes |
| --- | --- | --- |
| ECPay | https://developers.ecpay.com.tw/ | Public developer portal; used as primary index |
| NewebPay | https://www.newebpay.com/website/Page/content/download_api | API download area; the 幕前支付 PDF is downloadable anonymously via `https://www.newebpay.com/website/Page/download_file?name=<檔名>`（2026-12-16 實測） |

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
| https://www.newebpay.com/website/Page/download_file?name=%E7%B7%9A%E4%B8%8A%E4%BA%A4%E6%98%93%E2%94%80%E5%B9%95%E5%89%8D%E6%94%AF%E4%BB%98%E6%8A%80%E8%A1%93%E4%B8%B2%E6%8E%A5%E6%89%8B%E5%86%8A_NDNF-1.2.6.pdf | 《線上交易─幕前支付技術串接手冊》**NDNF-1.2.6**（下載區文件名「線上交易─幕前支付技術串接手冊_NDNF-1.2.6.pdf」；修訂紀錄最末列日期 2026/09/01） | Status=SUCCESS（4.2.2／4.2.3）；第 5 章錯誤代碼表（PDF 內頁碼 91–93）：MPG01002、01009、01012、01015、01023、01024、02001、02002、02003、03004、03008、03009、05005 |

先前引用的 MPG_1.1.1（firebasestorage／appspot）、MPG_1.0.5（luck.tw）副本與服務公告已全數移除，不再作為來源。

## Could not verify / blockers

1. **綠界完整交易狀態代碼表**：官方明確導向「廠商後台 → 系統設定 → 交易狀態代碼查詢」；公開頁僅範例代碼，無法匯出完整表。
2. **綠界 B2C 電子發票完整錯誤代碼**：官方導向「廠商後台 → 電子發票 → 系統設定 → 錯誤代碼查詢」；公開附錄僅字軌相關範例。
3. **綠界完整物流貨態代碼檔**：/7440/、/10200/ 指向後台查詢或下載檔；本次僅收錄 /7420/ 常用狀態表。物流業務錯誤公開英文明細見 /22544/，中文完整對照未在無需登入路徑取得。
4. **藍新錯誤代碼表只收錄 MPG 幕前支付章節**：官方表另有 ACC／MEM／TRA／NOR 等代碼（請退款、查詢等 API），本次尚未收錄；正式環境仍應以會員區最新版覆核。
5. **非官方彙整**（例如第三方 skill／GitHub 參考表）僅作線索，**未**作為代碼來源寫入 JSON。

## Quality rules applied

- Unique key = `provider + product + api_scope + code`
- Separated `http_status` / `transport` / `transaction_status` / `logistics_status` / `success` / `business_error` / `tax_id_verification`
- Success codes (B2C Issue `1`, TriggerIssue `4000003`／`4000004`) use `api_scope=success`, never `business_error`; B2C `1` is split into Issue (`success`) and GetCompanyNameByTaxID (`tax_id_verification`)
- `official_message` kept distinct from `explanation_zh_tw`
- Steps prefixed with「（建議）」when not copied from official step lists
- Traditional Chinese (Taiwan) for site-facing explanation and troubleshooting text
