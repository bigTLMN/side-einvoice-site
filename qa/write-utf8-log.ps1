# 統一以 UTF-8（無 BOM）寫入／追加 log，避免 Out-File -Encoding utf8（帶 BOM）與 Tee-Object（UTF-16）混用。
# 用法：
#   . .\qa\write-utf8-log.ps1
#   Write-Utf8Log -Path $log -Text "HEAD=$sha"
#   Invoke-Logged -Path $log -ScriptBlock { node qa/p5cqa.js }
param()

function Write-Utf8Log {
  param(
    [Parameter(Mandatory = $true)][string]$Path,
    [Parameter(Mandatory = $true)][AllowEmptyString()][string]$Text,
    [switch]$Append
  )
  $dir = Split-Path -Parent $Path
  if ($dir -and -not (Test-Path $dir)) {
    New-Item -ItemType Directory -Path $dir -Force | Out-Null
  }
  $enc = New-Object System.Text.UTF8Encoding $false
  if ($Append -and (Test-Path $Path)) {
    [System.IO.File]::AppendAllText($Path, $Text + [Environment]::NewLine, $enc)
  } else {
    [System.IO.File]::WriteAllText($Path, $Text + [Environment]::NewLine, $enc)
  }
}

function Invoke-Logged {
  param(
    [Parameter(Mandatory = $true)][string]$Path,
    [Parameter(Mandatory = $true)][scriptblock]$ScriptBlock
  )
  $output = & $ScriptBlock 2>&1 | ForEach-Object { "$_" }
  foreach ($line in $output) {
    Write-Utf8Log -Path $Path -Text $line -Append
    Write-Host $line
  }
  return $LASTEXITCODE
}
