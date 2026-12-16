# 台灣發票金流串接筆記（einvoice.tmfdesk.com）

自架網站電子發票／金流／物流串接服務的靜態網站。純 Python 產生靜態 HTML，零前端建置、CPU 負擔極低。

- 正式網址：https://einvoice.tmfdesk.com
- 本機位置（TLMN）：D:\side-einvoice-site
- 本機服務：http://127.0.0.1:8796 （serve.py，只綁 127.0.0.1）
- 對外：Cloudflare 具名通道 `side-site`（設定檔 ops\side-site-tunnel.yml，與 tmf-site 完全分開）
- 排程工作：`side-site-web`（本機網站）、`side-site-tunnel`（通道），登入時自動啟動、每 5 分鐘檢查，掉了會自動重啟

## 目錄

| 路徑 | 用途 |
| --- | --- |
| content/articles/*.md | 文章（Markdown + front matter） |
| content/pages/*.html | 首頁、服務、關於頁的內容片段 |
| static/ | CSS、favicon（輸出到 /assets/） |
| site.json | 網站名稱、網址、選單、各頁 meta |
| build.py | 產生 public/（含 sitemap.xml、robots.txt、feed.xml、404） |
| serve.py | 極簡靜態伺服器（不列目錄、乾淨網址） |
| ops/ | 排程與通道的啟動腳本、通道設定 |
| public/ | 產出（可隨時重建，不進 git） |

需求：Python 3.9+ 與 `markdown` 套件（TLMN 已安裝）。

## 建置與預覽

```powershell
cd D:\side-einvoice-site
python build.py --check    # 只檢查（front matter、簡體字）
python build.py            # 產生 public/；伺服器直接讀 public/，不用重啟
```

## 新增一篇文章（例行發文流程）

1. 新增檔案 `content/articles/YYYY-MM-DD-<slug>.md`，開頭必須是：

```
---
title: 文章標題
slug: 小寫英數與連字號，例如 newebpay-mpg-tutorial
description: 80~120 字摘要（搜尋結果會顯示）
date: 2026-12-20
updated: 2026-12-20
tags: 藍新, 金流
draft: false
---
```

2. 內文規則：
   - 全部繁體中文（台灣用語），不可出現簡體字（build.py 會擋常見簡體字，失敗就不會發布）；不提中國大陸。
   - 不要加「本文由 AI 協助生成」這類 AI 標示（Ted 2026-12-16 決定移除）。文末免責聲明由模板自動加上，不用自己寫。
   - API 網址、欄位、測試參數一律以實際抓到的官方文件為準，文末列「參考資料」連結。不可編造數字、價格、客戶見證或法律結論。
   - 內部連結用 `/articles/<slug>/`。
3. 發布（在 TLMN PowerShell）：

```powershell
cd D:\side-einvoice-site
python build.py --check
python build.py
git add -A
git commit -m "article: <slug>"
```

4. 驗證（從任何外部機器）：

```bash
curl -s -o /dev/null -w "%{http_code}\n" https://einvoice.tmfdesk.com/articles/<slug>/
curl -s https://einvoice.tmfdesk.com/sitemap.xml | grep <slug>
```

草稿：front matter 設 `draft: true` 就不會輸出。

## 維運

```powershell
Get-ScheduledTask side-site-web, side-site-tunnel | Select TaskName, State
Start-ScheduledTask side-site-web      # 手動啟動
Start-ScheduledTask side-site-tunnel
cloudflared tunnel info side-site
```

注意：不要動 tmf-site 通道、~/.cloudflared/config.yml（agent 通道在用）或 8790 埠。本站只用 side-site 通道與 8796 埠。
