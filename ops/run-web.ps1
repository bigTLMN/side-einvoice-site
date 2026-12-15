# side-site-web：本機靜態網站（127.0.0.1:8796），掉了 5 秒後自動重啟
$ErrorActionPreference = 'Continue'
$root = 'D:\side-einvoice-site'
$py = 'C:\Users\user\AppData\Local\Programs\Python\Python39\python.exe'
New-Item -ItemType Directory -Force -Path "$root\logs" | Out-Null
while ($true) {
    $busy = netstat -ano -p TCP | Select-String -SimpleMatch '127.0.0.1:8796 ' | Select-String 'LISTENING'
    if (-not $busy) {
        Add-Content "$root\logs\web.log" ("{0} start serve.py" -f (Get-Date -Format s))
        & $py "$root\serve.py" 8796 2>> "$root\logs\web-error.log"
        Add-Content "$root\logs\web.log" ("{0} serve.py exited {1}" -f (Get-Date -Format s), $LASTEXITCODE)
    }
    Start-Sleep -Seconds 5
}
