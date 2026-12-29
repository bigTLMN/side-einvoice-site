#!/bin/bash
# einvoice.tmfdesk.com — 部署腳本：git pull → build → 重啟 einvoice-site → 清除圖示 CDN 舊快取
# 用法：bash /srv/sites/einvoice/deploy.sh
set -euo pipefail
D=/srv/sites/einvoice
cd "$D"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$D/.pydeps"

echo "[1/5] git pull (fast-forward only)"
git status --porcelain --untracked-files=no | grep -q . && { echo "工作目錄有未提交修改，停止："; git status -s; exit 1; }
GIT_TERMINAL_PROMPT=0 git pull --ff-only
git log --oneline -1

echo "[2/5] build 到暫存目錄"
TMP=$(mktemp -d /tmp/einvoice-build.XXXXXX)
trap 'rm -rf "$TMP"' EXIT
PYTHONPATH="$TMP/.pydeps" true
cp -a build.py site.json content data static sitekit "$TMP"/ 2>/dev/null || true
[ -d tools ] && cp -a tools "$TMP"/
( cd "$TMP" && python3 build.py )
[ -f "$TMP/public/index.html" ] && [ -f "$TMP/public/sitemap.xml" ] || { echo "build 輸出不完整，停止"; exit 1; }

echo "[3/5] 換上新的 public/（舊版保留為 public.prev）"
rm -rf "$D/public.prev"
[ -d "$D/public" ] && mv "$D/public" "$D/public.prev"
mv "$TMP/public" "$D/public"

echo "[4/5] 重啟 einvoice-site"
systemctl --user restart einvoice-site.service
sleep 2
code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8796/)
sm=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8796/sitemap.xml)
echo "local / -> $code, /sitemap.xml -> $sm"
if [ "$code" != 200 ] || [ "$sm" != 200 ]; then
  echo "驗證失敗，回復 public.prev"
  rm -rf "$D/public"; [ -d "$D/public.prev" ] && mv "$D/public.prev" "$D/public"
  systemctl --user restart einvoice-site.service
  exit 1
fi
systemctl --user is-active einvoice-site.service

echo "[5/5] 清除未版本化圖示的 CDN 舊快取"
python3 "$D/tools/purge_cdn_cache.py" --verify
echo "DEPLOY OK"
