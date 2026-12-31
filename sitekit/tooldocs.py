# -*- coding: utf-8 -*-
"""工具頁可索引說明文字（靜態 HTML，不含使用者輸入）。"""
from sitekit.icons import icon
from sitekit.toolkit import esc


def cmv_docs():
    return """
<section id="about" aria-labelledby="about-h">
<h2 id="about-h">這個工具做什麼</h2>
<p>依綠界官方檢查碼規格，在瀏覽器本機計算或驗證 CheckMacValue。預設使用 <strong>SHA256</strong>（全方位金流目前使用的檢查碼）；也可改選 <strong>MD5</strong>，供綠界物流等仍採 MD5 的 API 使用。請依實際串接的產品選擇雜湊方式，不要把物流 MD5 套到全方位金流。</p>
</section>
<section id="scope" aria-labelledby="scope-h">
<h2 id="scope-h">實際支援範圍</h2>
<ul>
<li>雜湊：SHA-256（預設）或 MD5</li>
<li>URL Encode：綠界「.NET 編碼(ecpay)」規則（空白轉 <code>+</code>；<code>- _ . ! * ( )</code> 不編碼）</li>
<li>輸入格式：JSON 物件、Key／Value 表格、<code>application/x-www-form-urlencoded</code> 表單字串、逐行 <code>key=value</code></li>
<li>表單字串開頭的 <code>?</code> 會略過；若改成一行一個 <code>key=value</code>，表單字串模式也會自動辨識</li>
<li>模式：計算、驗證（本機重算後比對；SHA256 預期 64 碼，MD5 預期 32 碼）</li>
</ul>
<p>不支援：自行呼叫綠界 API、自動組出可付款的表單、或把檢查碼當成付款成功的證明。</p>
</section>
<section id="steps" aria-labelledby="steps-h">
<h2 id="steps-h">官方計算步驟對照</h2>
<ol>
<li>排除 CheckMacValue 參數</li>
<li>其餘參數依名稱字母順序排序（不分大小寫），以 <code>&amp;</code> 串接</li>
<li>最前面加上 <code>HashKey=</code>，最後面加上 <code>&amp;HashIV=</code></li>
<li>依綠界 .NET 編碼規則做 URL Encode 後整串轉小寫</li>
<li>以 SHA256 或 MD5 雜湊，再轉大寫十六進位，即為 CheckMacValue</li>
</ol>
<p>SHA256 官方範例（公開測試特店 3002607，<strong>綠界公開測試用金鑰</strong>）的預期檢查碼為 <code>6C51C9E6888DE861FD62FB1DD17029FC742634498FD813DC43D4243B5685B840</code>。MD5 官方範例（物流測試特店 2000933，同樣是<strong>綠界公開測試用金鑰</strong>）的預期檢查碼為 <code>692FD6E2CDB539CCDB7206C76DC239AD</code>。可用對應的載入範例按鈕帶入。</p>
</section>
<section id="faq" aria-labelledby="faq-h">
<h2 id="faq-h">常見錯誤</h2>
<dl class="tk-faq">
<dt>檢查碼對不上</dt>
<dd>先確認 URL Encode 是否符合 .NET 規則（空白為 <code>+</code>，且 <code>!</code> 等字元未被編碼）、是否誤把 CheckMacValue 算進去、參數值是否被框架裁切空白或截斷商品名稱，以及 SHA256／MD5 是否選對。</dd>
<dt>驗證模式顯示一致，但訂單沒更新</dt>
<dd>檢查碼一致只代表參數與金鑰相符。仍需確認 <code>RtnCode</code>、金額與訂單狀態，必要時用查詢訂單 API。</dd>
<dt>JSON 裡的金額寫成數字</dt>
<dd>工具會依數字原文計算並提出警告；建議改成字串，避免其他語言解析時改寫數值或去掉前導零。</dd>
<dt>全方位金流要用 MD5 嗎？</dt>
<dd>不用。全方位金流目前使用 SHA256。MD5 檢查碼用於綠界物流等仍採 MD5 的 API。</dd>
</dl>
</section>
""".strip()


def aes_docs():
    return """
<section id="about" aria-labelledby="about-h">
<h2 id="about-h">這個工具做什麼</h2>
<p>依綠界 <strong>B2C 電子發票</strong> Data 封包規格，在瀏覽器本機做 AES-128-CBC（PKCS7）加密與解密。第一版只處理 Data 字串本身，不會組出完整 API 請求，也不會呼叫綠界主機。</p>
</section>
<section id="scope" aria-labelledby="scope-h">
<h2 id="scope-h">實際支援範圍</h2>
<ul>
<li>演算法：AES-128、CBC、PKCS7（由 Web Crypto 處理填充，本工具不再自行填充）</li>
<li>流程（加密）：JSON 明文 → URL Encode → AES → Base64</li>
<li>流程（解密）：Base64 → AES → URL Decode → 文字（再檢查是否為 JSON）</li>
<li>URL Encode：百分比編碼可選大寫或小寫十六進位（只改 <code>%XX</code> 的字母，不改 JSON 內容的英文字母）</li>
</ul>
<p>HashKey、HashIV 必須剛好 16 個 UTF-8 位元組；長度不符時會拒絕計算，不會自動補齊或截斷。</p>
</section>
<section id="vectors" aria-labelledby="vectors-h">
<h2 id="vectors-h">官方測試向量</h2>
<p>公開測試特店 2000132，明文 <code>{"Name":"Test","ID":"A123456789"}</code>：</p>
<ul>
<li>百分比大寫 → 密文以 <code>uvI4yrErM37X...</code> 開頭</li>
<li>百分比小寫 → 密文以 <code>ZD/z07UvdmL3...</code> 開頭</li>
</ul>
<p>兩種密文解密後的 JSON 相同。請用「載入官方測試範例」驗證；金流與電子發票的測試金鑰不可混用。</p>
</section>
<section id="faq" aria-labelledby="faq-h">
<h2 id="faq-h">常見錯誤</h2>
<dl class="tk-faq">
<dt>解密失敗（填充錯誤）</dt>
<dd>可能是 HashKey／HashIV 錯誤、密文截斷，或資料不是本規格的 AES-128-CBC。Web Crypto 無法分辨是哪一種，本工具也不會斷定一定是金鑰錯誤。</dd>
<dt>解密成功但不是 JSON</dt>
<dd>會顯示實際文字並警告，不會偽造 JSON。</dd>
<dt>AES 解密成功就代表資料可信嗎？</dt>
<dd>不是。AES-CBC 不提供完整性驗證；請搭配 HTTPS、回應 <code>RtnCode</code> 與查詢 API。</dd>
</dl>
</section>
""".strip()


def tradeinfo_docs():
    return """
<section id="about" aria-labelledby="about-h">
<h2 id="about-h">這個工具做什麼</h2>
<p>依藍新金流 <strong>MPG 幕前支付</strong>技術串接手冊（文件版本 MPG_1.1.1、程式版本 1.6）的 TradeInfo 規格，在瀏覽器本機做 AES-256-CBC 加密與解密。密文為小寫十六進位；可選同時計算 TradeSha。</p>
</section>
<section id="scope" aria-labelledby="scope-h">
<h2 id="scope-h">實際支援範圍</h2>
<ul>
<li>演算法：AES-256、CBC；填充對齊官方 OPENSSL_ZERO_PADDING（本工具以 32-byte PKCS7 風格實作並剝除 Web Crypto 額外區塊）</li>
<li>HashKey 32 位元組、HashIV 16 位元組；長度不符時拒絕計算</li>
<li>參數組字串：PHP <code>http_build_query</code> 風格（保留輸入順序）</li>
<li>模式：加密、解密；加密可同時計算 TradeSha</li>
</ul>
<p>不支援：呼叫藍新 API、產生可付款表單、或涵蓋非 MPG 幕前支付的其他藍新產品線。</p>
<p><strong>適用版本與限制：</strong>本工具維持對照 <strong>MPG_1.1.1</strong>（程式 1.6）的 32-byte 自訂填充實作。NDNF-1.2.6 §4.1.1 範例使用 OpenSSL 標準 16-byte PKCS7；在部分明文長度下兩者密文可能相同，在其他長度（尤其明文長度 mod 32 &lt; 16）下可能不同。官方向量通過不代表完整支援 NDNF-1.2.6；本工具<strong>未</strong>新增 NDNF 模式。</p>
</section>
<section id="vectors" aria-labelledby="vectors-h">
<h2 id="vectors-h">官方測試向量（MPG_1.1.1）</h2>
<p>Key <code>12345678901234567890123456789012</code>／IV <code>1234567890123456</code>；參數含 MerchantID=3430112、Amt=40、ItemDesc=UnitTest 等。預期 TradeInfo 以 <code>ff91c8aa01379e4d...</code> 開頭，TradeSha 為 <code>EA0A6CC37F40C1EA5692E7CBB8AE097653DF3E91365E6A9CD7E91312413C7BB8</code>。可用「載入官方 MPG 範例」驗證。</p>
</section>
<section id="faq" aria-labelledby="faq-h">
<h2 id="faq-h">常見錯誤</h2>
<dl class="tk-faq">
<dt>密文對不上官方範例</dt>
<dd>確認參數順序、HashKey／HashIV 長度，以及是否誤用綠界的 AES-128／URL Encode 規則。若對照的是 NDNF-1.2.6 範例，請注意填充區塊大小可能與本工具（MPG_1.1.1／32-byte）不同。</dd>
<dt>解密成功就代表交易可信嗎？</dt>
<dd>不是。AES 成功只表示密文可解密；完整性請另驗 TradeSha，業務結果請依通知狀態與查詢 API。</dd>
<dt>和其他藍新 API 通用嗎？</dt>
<dd>本工具只對照 MPG 幕前支付 MPG_1.1.1／程式 1.6；其他產品線請以官方文件為準。</dd>
</dl>
</section>
""".strip()


def tradesha_docs():
    return """
<section id="about" aria-labelledby="about-h">
<h2 id="about-h">這個工具做什麼</h2>
<p>依藍新金流 MPG 幕前支付規格，在瀏覽器本機計算或驗證 TradeSha：對 <code>HashKey={key}&amp;{TradeInfo}&amp;HashIV={iv}</code> 做 SHA-256 後轉大寫十六進位。</p>
</section>
<section id="scope" aria-labelledby="scope-h">
<h2 id="scope-h">實際支援範圍</h2>
<ul>
<li>雜湊：SHA-256 → 大寫 Hex</li>
<li>不做綠界式參數排序、整串 URL Encode 或轉小寫</li>
<li>模式：計算、驗證（本機重算後比對）</li>
</ul>
<p>TradeInfo 請先由<a href="/tools/newebpay-tradeinfo/">TradeInfo 工具</a>產生或貼上通知原文；本工具不會呼叫藍新主機。</p>
</section>
<section id="steps" aria-labelledby="steps-h">
<h2 id="steps-h">計算步驟</h2>
<ol>
<li>準備完整 TradeInfo 字串（大小寫依原文）</li>
<li>組成 <code>HashKey=...&amp;TradeInfo...&amp;HashIV=...</code></li>
<li>SHA-256，再轉大寫十六進位</li>
</ol>
<p>官方 MPG_1.1.1 範例預期值：<code>EA0A6CC37F40C1EA5692E7CBB8AE097653DF3E91365E6A9CD7E91312413C7BB8</code>。</p>
</section>
<section id="faq" aria-labelledby="faq-h">
<h2 id="faq-h">常見錯誤</h2>
<dl class="tk-faq">
<dt>TradeSha 不一致</dt>
<dd>常見原因是 TradeInfo 被截斷、大小寫被改寫，或 HashKey／HashIV 與加密時不同。</dd>
<dt>一致就代表付款成功嗎？</dt>
<dd>不代表。TradeSha 只驗證組合字串與金鑰；仍須確認 Status、金額與訂單狀態。</dd>
</dl>
</section>
""".strip()


def invreq_docs():
    return """
<section id="about" aria-labelledby="about-h">
<h2 id="about-h">這個工具做什麼</h2>
<p>依綠界 <strong>B2C 電子發票「一般開立發票」</strong>（Issue）規格，在瀏覽器本機組出外層 Request JSON：含 MerchantID、RqHeader.Timestamp，以及 AES 加密後的 Data。不會送出請求。</p>
</section>
<section id="scope" aria-labelledby="scope-h">
<h2 id="scope-h">實際支援範圍</h2>
<ul>
<li>第一版只涵蓋 B2C Issue；不涵蓋作廢、折讓、查詢或其他發票 API</li>
<li>AES-128-CBC Data 加密流程與本站「電子發票 AES」工具相同</li>
<li>Timestamp 使用 Unix 秒（瀏覽器本機時間），不另加 GMT+8 偏移</li>
<li>顯示測試／正式 Endpoint 與 Content-Type，但沒有送出按鈕</li>
</ul>
<p>本機欄位檢查會標示「已涵蓋」與「未涵蓋」的規則；通過本機檢查不代表綠界伺服器一定接受。</p>
</section>
<section id="steps" aria-labelledby="steps-h">
<h2 id="steps-h">產生流程</h2>
<ol>
<li>準備 Data JSON（含 Items 等欄位）</li>
<li>URL Encode → AES-128-CBC → Base64 得到 Data</li>
<li>組出 <code>{"MerchantID","RqHeader":{"Timestamp"},"Data"}</code></li>
</ol>
<p>測試特店 2000132 的官方測試金鑰可一鍵載入；Endpoint 請對照官方文件 7896／7958。</p>
</section>
<section id="faq" aria-labelledby="faq-h">
<h2 id="faq-h">常見錯誤</h2>
<dl class="tk-faq">
<dt>本機通過但綠界退回</dt>
<dd>可能是字軌、統編即時驗證、平台商綁定等伺服器端規則；請看「未涵蓋」清單並以測試環境實測。</dd>
<dt>為什麼沒有送出按鈕？</dt>
<dd>金鑰與交易資料不應經由本站轉送。請複製 Request 到你的後端或 API 測試工具送出。</dd>
</dl>
</section>
""".strip()


def webhook_docs():
    return """
<section id="about" aria-labelledby="about-h">
<h2 id="about-h">這個工具做什麼</h2>
<p>把金流或發票服務商 POST 到你伺服器的通知原文，在瀏覽器本機解析成表格、標出常見重要欄位，並可選填金鑰做綠界 CheckMacValue 或藍新 TradeSha／TradeInfo 的本機驗證。不會代收 Webhook。</p>
</section>
<section id="scope" aria-labelledby="scope-h">
<h2 id="scope-h">實際支援範圍</h2>
<ul>
<li>格式：自動偵測、表單字串、JSON、原始文字</li>
<li>顯示參數表、URL Decode 對照、重要欄位標示</li>
<li>選填金鑰時：綠界 CheckMacValue 比對；藍新 TradeSha 比對與 TradeInfo 解密</li>
<li>沒有金鑰時顯示「尚未驗證」</li>
</ul>
<p>不支援：自動向 URL 抓取、公開接收端點、把 Payload 當 HTML 渲染，或以瀏覽器工具取代伺服器端正式驗證。</p>
</section>
<section id="steps" aria-labelledby="steps-h">
<h2 id="steps-h">建議使用方式</h2>
<ol>
<li>從伺服器 log 或測試工具複製原始 body</li>
<li>貼上後解析，核對金額、訂單編號與狀態欄位</li>
<li>若有測試金鑰，再勾選驗證簽章／密文</li>
<li>正式環境仍須在伺服器完成完整驗證與冪等處理</li>
</ol>
</section>
<section id="faq" aria-labelledby="faq-h">
<h2 id="faq-h">常見錯誤</h2>
<dl class="tk-faq">
<dt>為什麼顯示尚未驗證？</dt>
<dd>未填 HashKey／HashIV，或 Payload 缺少對應簽章欄位。這不代表通知無效，只是本工具沒有執行比對。</dd>
<dt>可以貼網址讓工具去抓嗎？</dt>
<dd>不行。請自行貼上 body 原文，避免金鑰與交易資料經由本站轉送。</dd>
</dl>
</section>
""".strip()


def errcodes_docs():
    return """
<section id="about" aria-labelledby="about-h">
<h2 id="about-h">這個工具做什麼</h2>
<p>查詢台灣金流與電子發票常見的 API 錯誤代碼、交易狀態碼與業務錯誤說明。資料來自可公開驗證的官方文件整理，搜尋在瀏覽器本機完成。</p>
</section>
<section id="scope" aria-labelledby="scope-h">
<h2 id="scope-h">實際支援範圍</h2>
<ul>
<li>服務商：綠界 ECPay、藍新 NewebPay（以知識庫實際收錄為準）</li>
<li>產品：全方位金流、B2C 電子發票、物流、藍新 MPG</li>
<li>可搜尋：錯誤代碼、官方訊息、中文說明關鍵字</li>
<li>可篩選：服務商、產品；精確代碼優先排序</li>
</ul>
<p>不涵蓋：無法自公開頁面驗證的完整後台代碼表、AI 臆造的代碼，或以本工具取代官方最新文件。</p>
</section>
<section id="faq" aria-labelledby="faq-h">
<h2 id="faq-h">常見錯誤</h2>
<dl class="tk-faq">
<dt>為什麼查不到某個代碼？</dt>
<dd>綠界完整交易狀態與電子發票錯誤表常需登入廠商後台；藍新目前只收錄 MPG 幕前支付錯誤代碼表，其他代碼請查官方技術串接手冊。知識庫查無資料時請改查官方文件，本工具不會捏造答案。</dd>
<dt>HTTP 200 代表交易成功嗎？</dt>
<dd>不代表。HTTP 狀態、傳輸層 TransCode、交易狀態 RtnCode／Status 與業務錯誤碼意義不同，請依各筆資料的 api_scope 解讀。</dd>
</dl>
</section>
""".strip()


def jsonfmt_docs():
    return """
<section id="about" aria-labelledby="about-h">
<h2 id="about-h">這個工具做什麼</h2>
<p>在瀏覽器本機格式化、壓縮或驗證 JSON。優先保留原始數字 token 與鍵順序，避免用 <code>JSON.parse</code>→<code>JSON.stringify</code> 默默改寫資料。</p>
</section>
<section id="scope" aria-labelledby="scope-h">
<h2 id="scope-h">實際支援範圍</h2>
<ul>
<li>Pretty Print（2／4 空白縮排）、Minify、語法驗證</li>
<li>重複鍵名與可能被 JavaScript Number 改寫的數字會提出警告</li>
<li>字元數與 UTF-8 位元組數；長輸入獨立捲動</li>
</ul>
<p>輸入有合理大小上限；不會執行輸入內容，也不會自動修正非法 JSON。</p>
</section>
<section id="faq" aria-labelledby="faq-h">
<h2 id="faq-h">常見錯誤</h2>
<dl class="tk-faq">
<dt>出現「數字可能被改寫」警告</dt>
<dd>代表該數字寫法無法被 JavaScript Number 無損表示（例如超過安全整數或指數寫法）。輸出仍保留原文 token。下游程式可能改寫長整數，識別碼建議以字串傳遞。</dd>
<dt>重複鍵名怎麼辦？</dt>
<dd>工具會警告並依原文保留多個鍵；許多解析器只保留最後一個。建議先修正來源 JSON。</dd>
</dl>
</section>
""".strip()


def invpayload_docs():
    return """
<section id="about" aria-labelledby="about-h">
<h2 id="about-h">這個工具做什麼</h2>
<p>依綠界 B2C 電子發票官方欄位，在瀏覽器本機組出<strong>開立 Issue、作廢 Invalid、折讓 Allowance</strong> 的 Data JSON。輸出可切換成完整 Request 結構 <code>{"MerchantID","RqHeader":{"Timestamp"},"Data"}</code>，或只看 Data。本工具<strong>不做 AES 加密</strong>，也不會呼叫綠界。</p>
</section>
<section id="scope" aria-labelledby="scope-h">
<h2 id="scope-h">實際支援範圍</h2>
<ul>
<li>開立：MerchantID、RelateNumber、買受人資料、Print、Donation、LoveCode、載具、TaxType、ClearanceMark、SalesAmount、InvType、vat、Items</li>
<li>作廢：MerchantID、InvoiceNo、InvoiceDate、Reason</li>
<li>折讓：MerchantID、InvoiceNo、InvoiceDate、AllowanceNotify、CustomerName、NotifyMail、NotifyPhone、AllowanceAmount、Items</li>
<li>即時格式化 JSON；基本格式警告不會阻擋輸出</li>
</ul>
<p>欄位名稱以綠界官方文件為準。需要加密 Data 時，請改用<a href="/tools/ecpay-invoice-aes/">電子發票 AES 工具</a>；需要含加密的開立封包時，請用<a href="/tools/ecpay-invoice-request/">電子發票 API 封包產生器</a>。</p>
</section>
<section id="steps" aria-labelledby="steps-h">
<h2 id="steps-h">建議使用方式</h2>
<ol>
<li>選擇開立、作廢或折讓，填入虛構測試資料或按「載入範例」</li>
<li>核對警告（載具格式、Print、金額加總、發票號碼與日期）</li>
<li>複製或下載 JSON；正式送出前仍須在後端做 AES 加密並呼叫綠界 API</li>
</ol>
</section>
<section id="faq" aria-labelledby="faq-h">
<h2 id="faq-h">常見錯誤</h2>
<dl class="tk-faq">
<dt>為什麼沒有加密後的 Data？</dt>
<dd>這個工具只負責組 JSON。綠界實際傳送的 Data 是加密字串，請把這裡的 Data JSON 交給 AES 工具或你的後端。</dd>
<dt>警告出現了還能複製 JSON 嗎？</dt>
<dd>可以。警告用來提醒常見格式問題，不會改寫或阻擋輸出；是否被綠界接受仍要以測試環境為準。</dd>
</dl>
</section>
""".strip()


def urlcodec_docs():
    return """
<section id="about" aria-labelledby="about-h">
<h2 id="about-h">這個工具做什麼</h2>
<p>依不同規格做 URL Encode／Decode：URI Component、表單編碼、綠界 CheckMacValue 的 URL Encode 階段，以及綠界電子發票 Data 用的百分比編碼。</p>
</section>
<section id="scope" aria-labelledby="scope-h">
<h2 id="scope-h">實際支援範圍</h2>
<ul>
<li>URI Component：<code>encodeURIComponent</code>／<code>decodeURIComponent</code></li>
<li>Form：空白轉 <code>+</code> 的 <code>application/x-www-form-urlencoded</code></li>
<li>綠界 CheckMacValue：重用已驗證的 .NET URL Encode；不是完整檢查碼</li>
<li>電子發票：重用已驗證的百分比編碼，可選 %XX 大小寫</li>
</ul>
<p>不會自動抓取輸入中的網址；非法百分比編碼會明確報錯。</p>
</section>
<section id="faq" aria-labelledby="faq-h">
<h2 id="faq-h">常見錯誤</h2>
<dl class="tk-faq">
<dt>為什麼 CheckMacValue 模式不能完整還原？</dt>
<dd>完整演算法在 URL Encode 之後會把整串轉小寫，這一步不可逆。本工具只處理 Encode 階段，請搭配 CheckMacValue 計算器做完整計算。</dd>
<dt>空白與加號搞混了</dt>
<dd>Form 模式把空白編成 <code>+</code>；URI Component 則編成 <code>%20</code>。解碼時請選對模式，否則 <code>+</code> 可能被當成加號而非空白。</dd>
</dl>
</section>
""".strip()


def taxid_docs():
    return """
<section id="about" aria-labelledby="about-h">
<h2 id="about-h">這個工具做什麼</h2>
<p>在瀏覽器本機即時檢查四種台灣電子發票常用字串：買受人<strong>統一編號</strong>、<strong>手機條碼載具</strong>、<strong>自然人憑證條碼</strong>與<strong>捐贈碼（愛心碼）</strong>。支援單筆驗證（含統一編號逐位加權拆解）與多筆批次貼上驗證，並可把批次結果匯出成 CSV。</p>
</section>
<section id="scope" aria-labelledby="scope-h">
<h2 id="scope-h">四種格式規則</h2>
<div class="tk-kv-wrap"><table>
<thead><tr><th scope="col">類型</th><th scope="col">規則</th><th scope="col">範例</th></tr></thead>
<tbody>
<tr><td>統一編號</td><td>8 碼半形數字，加權檢查碼須符合 112 年 4 月起的新制</td><td><code>04595257</code></td></tr>
<tr><td>手機條碼載具</td><td>共 8 碼，第 1 碼為 <code>/</code>，後 7 碼為 <code>0-9</code>、<code>A-Z</code>、<code>.</code>、<code>-</code>、<code>+</code></td><td><code>/AB12+-.</code></td></tr>
<tr><td>自然人憑證條碼</td><td>共 16 碼，前 2 碼大寫英文字母，後 14 碼數字</td><td><code>AB12345678901234</code></td></tr>
<tr><td>捐贈碼（愛心碼）</td><td>3～7 碼半形數字</td><td><code>168</code></td></tr>
</tbody></table></div>
<p>本工具不接受小寫字母，也不會自動去除前後空白；含空白的輸入會判定為不通過。</p>
</section>
<section id="steps" aria-labelledby="steps-h">
<h2 id="steps-h">統一編號檢查碼計算</h2>
<ol>
<li>8 碼數字依序乘上權重 <code>[1, 2, 1, 2, 1, 2, 4, 1]</code>。</li>
<li>乘積為兩位數時，把十位數與個位數相加；例如 <code>7 × 4 = 28</code>，計為 <code>2 + 8 = 10</code>。</li>
<li>財政部自 <strong>112 年 4 月（2023 年 4 月）</strong>起，加權總和可被 <strong>5</strong> 整除即合法。</li>
<li>特例：第 7 碼為 7 時，若總和不可被 5 整除，只要（總和＋1）可被 5 整除，也算合法。</li>
</ol>
<p>112 年 4 月以前的舊制是「總和可被 10 整除」。舊制合法的號碼在新制也合法，但像 <code>04595252</code>（總和 35）只有新制會通過。結果區會同時列出新制與舊制的判定，方便比對。</p>
</section>
<section id="faq" aria-labelledby="faq-h">
<h2 id="faq-h">常見問題</h2>
<dl class="tk-faq">
<dt>檢查碼通過代表這個統編存在嗎？</dt>
<dd>不代表。本工具只做格式與檢查碼運算，不查詢任何登記資料。</dd>
<dt>為什麼我的舊程式判定不合法？</dt>
<dd>舊程式可能仍使用「可被 10 整除」的規則，請改為可被 5 整除，並保留第 7 碼為 7 的特例。</dd>
<dt>批次驗證會上傳清單嗎？</dt>
<dd>不會。所有驗證與 CSV 產生都在瀏覽器內完成。</dd>
</dl>
</section>
""".strip()


def newebmpg_docs():
    return """
<section id="about" aria-labelledby="about-h">
<h2 id="about-h">這個工具做什麼</h2>
<p>依藍新金流 MPG 幕前支付規格，在瀏覽器本機一次完成 <code>TradeInfo</code>（AES-256-CBC）加解密與 <code>TradeSha</code>（SHA-256）計算、驗證。加密模式由參數產生 TradeInfo 與 TradeSha；解密模式還原明文並比對你提供的 TradeSha。</p>
</section>
<section id="scope" aria-labelledby="scope-h">
<h2 id="scope-h">規格摘要</h2>
<ul>
<li>HashKey 必須剛好 32 個位元組，HashIV 必須剛好 16 個位元組；長度不符時直接顯示錯誤，不會自動補齊或截斷。</li>
<li>明文是 URL 編碼的查詢字串，以 PHP <code>http_build_query</code> 風格組成，保留參數順序。</li>
<li>AES-256-CBC 使用 PKCS#7 風格填充，填充區塊為 32 位元組（與本站<a href="/tools/newebpay-tradeinfo/">TradeInfo 加解密工具</a>相同），密文轉小寫十六進位即為 TradeInfo。</li>
<li>TradeSha ＝ <code>SHA256("HashKey=" + HashKey + "&amp;" + TradeInfo + "&amp;HashIV=" + HashIV)</code>，轉大寫十六進位。</li>
</ul>
<p>只需要其中一步時，也可使用<a href="/tools/newebpay-tradeinfo/">TradeInfo 加解密工具</a>或<a href="/tools/newebpay-tradesha/">TradeSha 計算器</a>。</p>
</section>
<section id="steps" aria-labelledby="steps-h">
<h2 id="steps-h">官方手冊公開範例</h2>
<p>按「載入官方手冊範例」可帶入藍新 MPG 技術手冊的公開測試資料。<strong>公開範例用測試金鑰，請勿貼入正式環境密鑰。</strong></p>
<ul>
<li>加密前查詢字串：<code>MerchantID=MS127874575&amp;RespondType=String&amp;TimeStamp=1695795410&amp;Version=2.0&amp;MerchantOrderNo=Vanespl_ec_1695795410&amp;Amt=30&amp;ItemDesc=test&amp;NotifyURL=https%3A%2F%2Fwebhook.site%2Fd4db5ad1-2278-466a-9d66-78585c0dbadb</code></li>
<li>預期 TradeSha：<code>84E4D9F96537E029F8450BE1E759080F9AF6995921B7F6F9AAFDDD2C36E7B287</code></li>
</ul>
</section>
<section id="faq" aria-labelledby="faq-h">
<h2 id="faq-h">常見錯誤</h2>
<dl class="tk-faq">
<dt>TradeSha 不一致</dt>
<dd>確認 TradeInfo 大小寫與實際送出的字串完全一致，且 HashKey、HashIV 沒有多餘空白。</dd>
<dt>解密失敗或填充檢查失敗</dt>
<dd>通常是 HashKey／HashIV 不正確、密文複製不完整，或密文不是藍新 MPG 的 AES-256-CBC 格式。</dd>
<dt>解密成功代表付款成功嗎？</dt>
<dd>不代表。仍須驗證 TradeSha，並確認 Status、金額與訂單狀態。</dd>
</dl>
</section>
""".strip()


DOCS_BY_WIDGET = {
    "cmv": cmv_docs,
    "aes": aes_docs,
    "tradeinfo": tradeinfo_docs,
    "tradesha": tradesha_docs,
    "invreq": invreq_docs,
    "webhook": webhook_docs,
    "errcodes": errcodes_docs,
    "jsonfmt": jsonfmt_docs,
    "urlcodec": urlcodec_docs,
    "invpayload": invpayload_docs,
    "taxid": taxid_docs,
    "newebmpg": newebmpg_docs,
}


def docs_for(widget):
    fn = DOCS_BY_WIDGET.get(widget)
    return fn() if fn else ""


WIDGET_ICONS = {
    "cmv": "hash",
    "tradesha": "hash",
    "aes": "lock",
    "tradeinfo": "lock",
    "invreq": "invoice",
    "invpayload": "invoice",
    "webhook": "webhook",
    "errcodes": "bug",
    "jsonfmt": "code",
    "urlcodec": "link",
    "taxid": "shield",
    "newebmpg": "layers",
    "ecinv": "flask",
    "vat": "calculator",
}


def index_body(tools, aurl_fn, articles_by_slug):
    """工具首頁：分類、搜尋／篩選、已上線工具（無 Coming Soon）。"""
    n = len(tools)
    cats = [
        ("ecpay", "綠界 ECPay", "payment-einvoice",
         lambda t: t.get("provider") == "ecpay"),
        ("newebpay", "藍新 NewebPay", "payment",
         lambda t: t.get("provider") == "newebpay"),
        ("debug", "通用 · API 除錯", "debug",
         lambda t: t.get("category") == "debug" or t.get("widget") in (
             "webhook", "errcodes", "jsonfmt", "urlcodec")),
    ]

    def card_html(t):
        visible_chips = [c for c in t.get("chips", []) if c != "本機運算"][:2]
        chips = "".join('<span class="chip">%s</span>' % esc(c) for c in visible_chips)
        arts = []
        for slug in t.get("articles", []):
            a = articles_by_slug.get(slug)
            if a:
                label = a.get("short") or a.get("title") or slug
                arts.append('<a class="tk-tut" href="%s">%s</a>' % (aurl_fn(a), esc(label)))
        purpose = t.get("category") or ""
        provider = t.get("provider") or ""
        text = " ".join([
            t["title"], t.get("short", ""), t.get("description", ""),
            t.get("category_label", ""), " ".join(t.get("chips", [])),
            provider, purpose,
        ]).lower()
        purpose_v = t.get("purpose") or purpose
        widget = t.get("widget") or ""
        icon_name = WIDGET_ICONS.get(widget, "wrench")
        if provider == "ecpay":
            prov_cls = "tk-prov-ecpay"
        elif provider == "newebpay":
            prov_cls = "tk-prov-newebpay"
        else:
            prov_cls = "tk-prov-generic"
        title = t.get("short") or t["title"]
        tuts = ""
        if arts:
            tuts = (
                '<details class="tk-tuts"><summary>相關教學</summary>'
                '<div class="tk-tuts-list">%s</div></details>' % "".join(arts)
            )
        return (
            '<li class="tk-hub-item" data-tool-card data-provider="%s" data-purpose="%s" data-text="%s">'
            '<article class="tk-card %s">'
            '<div class="tk-card-top"><span class="tk-card-ic">%s</span>'
            '<p class="tk-cat">%s</p></div>'
            '<h3><a class="tk-card-link" href="/tools/%s/">%s</a></h3>'
            '<p class="tk-card-desc">%s</p><div class="tk-chips">%s</div>'
            '<div class="tk-card-ft">%s<span class="tk-card-go">開啟工具 %s</span></div>'
            '</article></li>'
            % (esc(provider), esc(purpose_v), esc(text), prov_cls,
               icon(icon_name), esc(t.get("category_label", "")),
               esc(t["slug"]), esc(title), esc(t["description"]), chips,
               tuts, icon("arrow"))
        )

    sections = []
    used = set()
    for cid, title, _purpose, pred in cats:
        items = [t for t in tools if pred(t)]
        if not items:
            continue
        for t in items:
            used.add(t["slug"])
        sections.append(
            '<section class="tk-hub-cat" data-hub-cat="%s" aria-labelledby="hub-%s-h">'
            '<h2 class="tk-sec-h" id="hub-%s-h">%s</h2>'
            '<ul class="tk-index-grid">%s</ul></section>'
            % (esc(cid), esc(cid), esc(cid), esc(title), "".join(card_html(t) for t in items))
        )
    rest = [t for t in tools if t["slug"] not in used]
    if rest:
        sections.append(
            '<section class="tk-hub-cat" data-hub-cat="other" aria-labelledby="hub-other-h">'
            '<h2 class="tk-sec-h" id="hub-other-h">其他</h2>'
            '<ul class="tk-index-grid">%s</ul></section>' % "".join(card_html(t) for t in rest)
        )

    privacy = (
        '<aside class="tk-privacy" aria-labelledby="tools-privacy-h">'
        '<details class="tk-privacy-more">'
        '<summary>%s<span class="tk-privacy-copy">'
        '<span class="tk-privacy-h" id="tools-privacy-h">本機運算・不上傳資料</span>'
        '<span class="tk-privacy-hint">請使用測試金鑰</span>'
        '</span></summary>'
        '<p class="tk-privacy-lead">本工具供 API 開發與測試使用，請優先使用測試環境金鑰及虛構交易資料。'
        '運算於瀏覽器本機完成，工具不會上傳或持久化保存您的輸入內容。</p>'
        '<ul><li>SHA-256 與 AES 使用瀏覽器內建 Web Crypto API；MD5 檢查碼以本機純 JavaScript 計算。都不會把金鑰或交易資料送到伺服器。</li>'
        '<li>不使用 Cookie、localStorage、sessionStorage、IndexedDB 保存敏感輸入。</li>'
        '<li>請勿輸入正式環境金鑰或真實客戶資料。</li></ul>'
        '</details></aside>'
        % icon("shield")
    )
    rel = []
    seen = set()
    for t in tools:
        for slug in t.get("articles", []):
            if slug in seen:
                continue
            a = articles_by_slug.get(slug)
            if not a:
                continue
            seen.add(slug)
            rel.append('<li><a href="%s"><span class="tk-rel-t">%s</span><span class="tk-rel-d">%s</span></a></li>'
                       % (aurl_fn(a), esc(a["title"]), esc(a["description"])))
    related = ""
    if rel:
        related = ('<section aria-labelledby="tools-rel-h"><h2 class="tk-sec-h" id="tools-rel-h">相關技術教學</h2>'
                   '<ul class="tk-rel-list">%s</ul></section>' % "".join(rel))

    filters = (
        '<div class="tk-hub-filters" role="search">'
        '<div class="tk-hub-q">'
        '<label class="sr-only" for="tk-tool-q">搜尋工具</label>'
        '%s'
        '<input id="tk-tool-q" class="tk-input" type="search" placeholder="搜尋 CheckMacValue、AES、統編…" '
        'data-tool-search autocomplete="off" spellcheck="false"></div>'
        '<label class="tk-filter-l" for="tk-filter-provider">服務商'
        '<select id="tk-filter-provider" class="tk-input" data-filter-provider>'
        '<option value="">全部服務商</option>'
        '<option value="ecpay">綠界 ECPay</option>'
        '<option value="newebpay">藍新 NewebPay</option>'
        '<option value="__none__">通用／未指定</option></select></label>'
        '<label class="tk-filter-l" for="tk-filter-purpose">用途'
        '<select id="tk-filter-purpose" class="tk-input" data-filter-purpose>'
        '<option value="">全部用途</option>'
        '<option value="checksum">檢查碼／簽章</option>'
        '<option value="crypto">加解密</option>'
        '<option value="packet">API 封包</option>'
        '<option value="debug">Webhook／除錯</option>'
        '<option value="lookup">代碼查詢</option>'
        '<option value="format">格式化／編碼</option>'
        '<option value="calc">稅額試算</option></select></label>'
        '<p class="tk-hub-count" data-hub-count aria-live="polite">顯示 %d／%d 個工具</p></div>'
        % (icon("search"), n, n)
    )

    featured = (
        '<section class="tk-hub-featured" aria-labelledby="hub-featured-h">'
        '<h2 class="tk-sec-h" id="hub-featured-h">常用免費工具</h2>'
        '<ul class="tk-hub-featured-list">'
        '<li><a href="/tools/ecpay-checkmacvalue/"><strong>CheckMacValue ↗</strong></a></li>'
        '<li><a href="/tools/einvoice-payload/"><strong>發票 JSON ↗</strong></a></li>'
        '</ul></section>'
    )
    funnel = monetization_html("tools")
    fee_compare = (
        '<aside class="fc-entry gw-tools-entry" aria-labelledby="tools-fee-compare-h">'
        '<div><p class="eyebrow">金流服務商選型</p><h2 class="sec-h sec-h-sm" id="tools-fee-compare-h">串接前先比較金流手續費</h2>'
        '<p><a href="/compare/ecpay-vs-newebpay/">綠界 ECPay vs 藍新 NewebPay 手續費比較與試算</a>：'
        '對照兩家官方公開費率，輸入月交易額與筆數估算手續費差額。</p></div></aside>'
    )

    return (
        '<div class="wrap tk-page" data-tools-hub>'
        '<nav class="crumbs" aria-label="麵包屑"><ol><li><a href="/">首頁</a></li>'
        '<li><a href="/tools/" aria-current="page">開發者工具</a></li></ol></nav>'
        '<header class="tk-hd"><h1>開發者工具箱</h1>'
        '<p class="tk-lead">綠界、藍新與電子發票串接工具，全部在瀏覽器本機運算。</p></header>%s%s%s'
        '%s'
        '<p class="tk-hub-empty" data-hub-empty hidden>沒有符合篩選條件的工具。</p>'
        '%s%s%s</div>'
    ) % (privacy, filters, featured, "".join(sections), fee_compare, related, funnel)


def monetization_html(kind="tools"):
    """工具頁底導引：不含價格。方案與金額只出現在 /services/#offers。"""
    mail_kit = "mailto:yixin0279@gmail.com?subject=%E9%A0%90%E8%B3%BC%EF%BC%9A%E9%9B%BB%E5%AD%90%E7%99%BC%E7%A5%A8%20Starter%20Kit"
    wrap = "tk-funnel" if kind == "tools" else "svc-funnel"
    return (
        '<section class="%s" id="kit-guide" aria-labelledby="kit-guide-h">'
        '<h2 class="tk-sec-h" id="kit-guide-h">需要可放進專案的電子發票骨架？</h2>'
        '<p class="tk-funnel-lead">Starter Kit 是綠界 ECPay 與 ezPay 電子發票的 Python／Node.js 雙實作，含加解密、欄位檢核、Webhook 驗簽與冪等處理。'
        '若需要代為串到測試或正式環境，可洽代串接服務。方案與價格請到<a href="/services/#offers">服務頁的方案區塊</a>查看。</p>'
        '<div class="tk-funnel-act">'
        '<a class="btn btn-primary btn-sm" href="/services/#offers">查看方案與價格</a>'
        '<a class="btn btn-ghost btn-sm" href="%s">Email 詢問</a>'
        '<a class="btn btn-ghost btn-sm" href="https://line.me/R/ti/p/@583fspad" target="_blank" rel="noopener">LINE 詢問</a>'
        '</div></section>'
    ) % (wrap, mail_kit)


def related_tools_html(tool, tools_by_slug, heading="相關開發者工具", hid="tk-rtools-h"):
    slugs = tool.get("related_tools") or []
    items = []
    for slug in slugs:
        t = tools_by_slug.get(slug)
        if not t or t.get("status") != "live":
            continue
        items.append(
            '<li><a href="/tools/%s/"><span class="tk-rel-t">%s</span>'
            '<span class="tk-rel-d">%s</span></a></li>'
            % (esc(t["slug"]), esc(t.get("short") or t["title"]), esc(t.get("description", "")))
        )
    if not items:
        return ""
    return ('<section class="tk-related" aria-labelledby="%s"><h2 class="tk-h2" id="%s">%s</h2>'
            '<ul class="tk-rel-list">%s</ul></section>' % (hid, hid, esc(heading), "".join(items)))


def tool_aside(tool, arts, aurl_fn, docs_links, tools_by_slug=None, contact=None):
    from sitekit.toolkit import official_docs, related_articles
    cta = (
        '<aside class="tk-cta" aria-labelledby="tk-cta-h"><h2 id="tk-cta-h">需要代為串接？</h2>'
        '<p>若網站需要代串電子發票或金流，可參考<a href="/services/">串接服務</a>說明。</p>'
        '<a class="btn btn-ghost btn-sm" href="/services/#contact">聯絡諮詢</a></aside>'
    )
    line_cta = ""
    if contact and contact.get("line_url") and contact.get("line_id"):
        line_cta = (
            '<aside class="tk-cta tk-line" aria-labelledby="tk-line-h"><h2 id="tk-line-h">LINE 官方帳號</h2>'
            '<p>串接卡關時，可直接加入 LINE 官方帳號詢問。</p>'
            '<a class="btn btn-ghost btn-sm" href="%s" target="_blank" rel="noopener">%s</a></aside>'
        ) % (esc(contact["line_url"]), esc(contact["line_id"]))
    return '<aside class="tk-aside">%s%s%s%s%s</aside>' % (
        related_articles(arts, aurl_fn),
        related_tools_html(tool, tools_by_slug or {}),
        official_docs(docs_links),
        cta,
        line_cta,
    )



def ecinv_docs():
    return """
<section id="about" aria-labelledby="about-h">
<h2 id="about-h">這個工具做什麼</h2>
<p>綠界 B2C 電子發票 API 會把業務資料放在 <code>Data</code> 欄位，流程是「JSON → URL Encode → AES-128-CBC（PKCS7 填充）→ Base64」。本工具在瀏覽器本機逐步顯示這兩個主要步驟，方便比對你的程式在哪一步開始不同；解密則反向還原並排版 JSON。</p>
</section>
<section id="steps" aria-labelledby="steps-h">
<h2 id="steps-h">加密與解密步驟</h2>
<ol>
<li><strong>加密</strong>：輸入 JSON、16 個 ASCII 字元的 HashKey 與 HashIV。工具先檢查 JSON 語法。</li>
<li><strong>步驟 ① URL Encode</strong>：依綠界電子發票 Data 使用的 PHP <code>urlencode</code> 規則，UTF-8 逐位元組編碼；空白轉 <code>+</code>；英數字與 <code>- _ .</code> 不編碼；其餘字元（含 <code>! * ( ) ' ~</code> 與中文）轉成 <code>%XX</code>。百分比編碼可選大寫或小寫。</li>
<li><strong>步驟 ② AES-128-CBC-PKCS7 ＋ Base64</strong>：以 HashKey 為金鑰、HashIV 為初始向量加密，再轉成標準 Base64，即為 <code>Data</code>。</li>
<li><strong>解密</strong>：貼上 Base64 的 <code>Data</code>，依序 Base64 解碼、AES 解密、URL Decode，最後顯示格式化 JSON；若結果不是有效 JSON，仍會顯示 URL Decode 後的原始文字。</li>
</ol>
<p>各步驟結果都有複製按鈕。若只需要既有的簡易版本，也可使用<a href="/tools/ecpay-invoice-aes/">綠界電子發票 AES 加解密工具</a>。</p>
</section>
<section id="errors" aria-labelledby="errors-h">
<h2 id="errors-h">常見錯誤提示</h2>
<ul>
<li>HashKey 或 HashIV 不是 16 個位元組：工具不會自動補齊或截斷。</li>
<li>JSON 語法錯誤：會指出錯誤所在的行與位置。</li>
<li>Data 不是合法的標準 Base64、長度不是 4 的倍數，或解碼後不是 16 的倍數。</li>
<li>PKCS#7 填充檢查不通過：通常是 HashKey 不正確、密文損毀，或資料不是以此規格加密。</li>
</ul>
</section>
<section id="faq" aria-labelledby="faq-h">
<h2 id="faq-h">常見問題</h2>
<dl class="tk-faq">
<dt>輸入的金鑰會被上傳嗎？</dt>
<dd>不會。加解密全部使用瀏覽器內建的 Web Crypto API 在本機完成，不會發出網路請求。</dd>
<dt>百分比編碼要用大寫還是小寫？</dt>
<dd>綠界官方文件兩種都提供了測試向量，解密後得到的 JSON 相同。請與你要對照的範例保持一致。</dd>
<dt>可以貼正式環境的金鑰嗎？</dt>
<dd>建議只使用測試金鑰。範例按鈕載入的是公開測試用金鑰，請勿貼入正式環境密鑰。</dd>
</dl>
</section>
"""


def vat_docs():
    return """
<section id="about" aria-labelledby="about-h">
<h2 id="about-h">這個工具做什麼</h2>
<p>在瀏覽器本機即時試算台灣 5% 營業稅：未稅與含稅雙向換算、退貨或折讓的稅額試算，以及多品項明細加上整單折扣的分攤計算。所有金額以「分」為單位的整數運算，稅額四捨五入到整數元。</p>
</section>
<section id="rules" aria-labelledby="rules-h">
<h2 id="rules-h">計算規則</h2>
<ul>
<li><strong>未稅 → 含稅</strong>：稅額 ＝ 四捨五入（未稅 × 0.05）；含稅 ＝ 未稅 ＋ 稅額。</li>
<li><strong>含稅 → 未稅</strong>：未稅 ＝ 四捨五入（含稅 ÷ 1.05）；稅額 ＝ 含稅 − 未稅。</li>
<li>若含稅金額含小數，先把稅額四捨五入到整數元，再以含稅減稅額回推未稅；若未稅四捨五入後會大於含稅，也改用同一方式，避免出現負的稅額或小數稅額。</li>
<li><strong>折讓稅額</strong>：可選擇輸入的是含稅折讓金額或未稅折讓金額，再套用上面相同的規則。</li>
<li>例如未稅 10 元，10 × 0.05 ＝ 0.5，四捨五入後稅額為 1 元。</li>
</ul>
</section>
<section id="order" aria-labelledby="order-h">
<h2 id="order-h">多品項與整單折扣</h2>
<ol>
<li>每列輸入品名、數量與單價；單價基準可統一設定為未稅或含稅，也可逐列指定。</li>
<li>整單折扣以品項預設基準計算；即使各列都改成另一種基準，仍依這個折扣基準扣除。</li>
<li>整單折扣依各品項金額比例分攤，每筆先取整數元；不足的尾差可選擇歸最後一筆或金額最大的一筆，結果表會標示。</li>
<li>若分攤後因含稅／未稅換算與四捨五入，實際扣抵和指定折扣不一致，會再調整分攤；仍無法對齊時會停止輸出並說明原因。</li>
<li>結果表與 CSV 的金額、分攤折扣、折扣後金額都使用同一折扣基準，因此各列加總會等於合計，且折扣前合計減折扣等於折扣後合計。</li>
<li>CSV 的「單價基準」是該列原始單價的含稅或未稅；「金額基準」是折扣基準，用來解讀金額、分攤折扣與折扣後金額。</li>
<li>每一列各自四捨五入計算稅額後加總，再與「由含稅總額回推」及「由未稅總額推算」的結果比較；只要出現 1 元以上的差異，就會以醒目提示標出尾差。</li>
<li>結果可匯出 UTF-8（含 BOM）的 CSV，可用 Excel 直接開啟。</li>
</ol>
</section>
<section id="faq" aria-labelledby="faq-h">
<h2 id="faq-h">常見問題</h2>
<dl class="tk-faq">
<dt>為什麼逐筆加總和總額回推會差 1 元？</dt>
<dd>每一列各自四捨五入時，捨去或進位的零頭會累積，和先加總再計算一次的結果可能不同。兩種做法都可能出現在不同系統中，對帳時要先確認對方採用哪一種。</dd>
<dt>發票上的稅額一定要用這個結果嗎？</dt>
<dd>不一定。實際記載方式與進位規則請以財政部規定與你使用的加值中心規格為準。</dd>
<dt>輸入的金額會被上傳嗎？</dt>
<dd>不會。所有試算與 CSV 產生都在瀏覽器內完成。</dd>
</dl>
</section>
"""
