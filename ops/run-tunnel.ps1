# side-site-tunnel：Cloudflare 具名通道 side-site（只用本專案的設定檔，不讀 ~/.cloudflared/config.yml）
$ErrorActionPreference = 'Continue'
$root = 'D:\side-einvoice-site'
$cf = (Get-Command cloudflared -ErrorAction SilentlyContinue).Source
if (-not $cf) { $cf = 'C:\Users\user\AppData\Local\Microsoft\WinGet\Packages\Cloudflare.cloudflared_Microsoft.Winget.Source_8wekyb3d8bbwe\cloudflared.exe' }
New-Item -ItemType Directory -Force -Path "$root\logs" | Out-Null
while ($true) {
    Add-Content "$root\logs\tunnel.log" ("{0} start tunnel" -f (Get-Date -Format s))
    & $cf tunnel --no-autoupdate --config "$root\ops\side-site-tunnel.yml" --logfile "$root\logs\cloudflared.log" --loglevel warn run side-site 2>$null
    Add-Content "$root\logs\tunnel.log" ("{0} tunnel exited {1}" -f (Get-Date -Format s), $LASTEXITCODE)
    Start-Sleep -Seconds 10
}
