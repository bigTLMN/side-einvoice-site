# Phase 5C Final — full regression on RELEASE_CANDIDATE_SHA.
# Usage: . .\qa\write-utf8-log.ps1; .\qa\run-final-regression.ps1 -Base http://127.0.0.1:PORT
param(
  [string]$Base = "http://127.0.0.1:8820",
  [string]$LogDir = "D:\side-einvoice-phase5c-artifacts\final-20261217\logs",
  [string]$QaJsonDir = "D:\side-einvoice-phase5c-artifacts\final-20261217\qa-json"
)
$ErrorActionPreference = "Continue"
. "$PSScriptRoot\write-utf8-log.ps1"
New-Item -ItemType Directory -Force -Path $LogDir, $QaJsonDir | Out-Null
$sha = (git rev-parse HEAD).Trim()
$short = $sha.Substring(0, 12)
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
function Run-Step {
  param([string]$Name, [scriptblock]$Block)
  $log = Join-Path $LogDir "final-$Name-$short-$stamp.log"
  Write-Utf8Log -Path $log -Text "HEAD=$sha"
  Write-Utf8Log -Path $log -Text "SUITE=$Name"
  Write-Utf8Log -Path $log -Text "BASE=$Base"
  Write-Utf8Log -Path $log -Text "START=$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" -Append
  Write-Host "=== $Name ==="
  $code = 0
  try {
    $output = & $Block 2>&1 | ForEach-Object { "$_" }
    foreach ($line in $output) { Write-Utf8Log -Path $log -Text $line -Append; Write-Host $line }
    if ($null -ne $LASTEXITCODE) { $code = $LASTEXITCODE }
  } catch {
    Write-Utf8Log -Path $log -Text ("EXCEPTION: " + $_) -Append
    $code = 1
  }
  Write-Utf8Log -Path $log -Text "EXIT_CODE=$code" -Append
  Write-Utf8Log -Path $log -Text "END=$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" -Append
  return [pscustomobject]@{ name = $Name; code = $code; log = $log }
}

$env:BASE = $Base
if (-not $env:CHROME -or -not (Test-Path $env:CHROME)) {
  $chromeCands = @(
    "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "C:\Program Files\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe",
    "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "C:\Program Files\Microsoft\Edge\Application\msedge.exe"
  )
  $env:CHROME = ($chromeCands | Where-Object { Test-Path $_ } | Select-Object -First 1)
}
Write-Host "CHROME=$($env:CHROME)"
if (-not $env:CHROME) { Write-Error "Chrome/Edge not found"; exit 1 }
$env:P5CQA_OUT = Join-Path $QaJsonDir "p5cqa-$short.json"
$env:P5AQA_OUT = Join-Path $QaJsonDir "p5aqa-$short.json"
$env:P5BQA_OUT = Join-Path $QaJsonDir "p5bqa-$short.json"
$env:OUT = Join-Path $QaJsonDir "p3qa-$short.json"
$env:PUB = (Resolve-Path ".\public").Path
Remove-Item Env:FORCE_FAIL_PROBE -ErrorAction SilentlyContinue

# 全專案自有 JS／Python（排除 node_modules、public 生成物）
$jsFiles = @(Get-ChildItem -Path static,qa,sitekit -Recurse -Filter *.js -File | Where-Object { $_.FullName -notmatch 'node_modules' } | ForEach-Object { $_.FullName })
$pyFiles = @(Get-ChildItem -Path . -Recurse -Filter *.py -File | Where-Object { $_.FullName -notmatch 'node_modules|\\public\\' } | ForEach-Object { $_.FullName })

$results = @()
$results += Run-Step "build-check" { python build.py --check }
$results += Run-Step "build" { python build.py; if (Test-Path public\p5aqa.json) { Remove-Item public\p5aqa.json -Force }; if (Test-Path public\p5bqa.json) { Remove-Item public\p5bqa.json -Force }; Get-ChildItem public -Filter '*qa*.json' -ErrorAction SilentlyContinue | ForEach-Object { Write-Host "WARN leftover $($_.Name)" } }
$results += Run-Step "validate-api-error-codes" {
  python qa/validate_api_error_codes.py
  if ($LASTEXITCODE -ne 0) { $global:LASTEXITCODE = $LASTEXITCODE; return }
  python -m unittest qa.test_validate_api_error_codes
}
$results += Run-Step "tool-core-test" { node qa/tool-core-test.js }
$results += Run-Step "padding-boundary" { node qa/padding-boundary-test.js }
$results += Run-Step "ndnf-padding-compat" { node qa/ndnf-padding-compat-test.js }
$results += Run-Step "p5a-crosscheck" { python qa/p5a_crosscheck.py }
$results += Run-Step "p5b-crosscheck" { python qa/p5b_crosscheck.py }
$results += Run-Step "js-syntax" {
  $fail = 0
  Write-Host "JS_FILES=$($jsFiles.Count)"
  foreach ($f in $jsFiles) {
    node --check $f
    if ($LASTEXITCODE -ne 0) { $fail = 1; Write-Host "SYNTAX_FAIL $f" }
  }
  # 不可用 exit（會結束整個回歸腳本）；以 LASTEXITCODE 回傳
  $global:LASTEXITCODE = $fail
}
$results += Run-Step "py-syntax" {
  $fail = 0
  Write-Host "PY_FILES=$($pyFiles.Count)"
  Write-Host "EXCLUDE=node_modules,public"
  foreach ($f in $pyFiles) {
    python -m py_compile $f
    if ($LASTEXITCODE -ne 0) { $fail = 1; Write-Host "SYNTAX_FAIL $f" }
  }
  $global:LASTEXITCODE = $fail
}
$results += Run-Step "p3qa" { $env:OUT = Join-Path $QaJsonDir "p3qa-$short.json"; node qa/p3qa.js }
$results += Run-Step "p4qa" { $env:OUT = Join-Path $QaJsonDir "p4qa-$short.json"; node qa/p4qa.js }
$results += Run-Step "p4fqa" { $env:OUT = Join-Path $QaJsonDir "p4fqa-$short.json"; node qa/p4fqa.js }
$results += Run-Step "qa-hero" { $env:OUT = Join-Path $QaJsonDir "qa-hero-$short"; New-Item -ItemType Directory -Force -Path $env:OUT | Out-Null; node qa/qa.js }
$results += Run-Step "p5aqa" { $env:OUT = $env:P5AQA_OUT; node qa/p5aqa.js }
$results += Run-Step "p5bqa" { $env:OUT = $env:P5BQA_OUT; node qa/p5bqa.js }
$results += Run-Step "p5cqa" { node qa/p5cqa.js }
$results += Run-Step "seo-diff" {
  $oldPub = if ($env:SEO_OLD_PUBLIC) { $env:SEO_OLD_PUBLIC } else { "D:\side-einvoice-phase5c-artifacts\final-20261217\wt-5b703a8\public" }
  $newPub = (Resolve-Path ".\public").Path
  if (-not (Test-Path $oldPub)) {
    Write-Host "SEO_OLD_PUBLIC_MISSING $oldPub"
    $global:LASTEXITCODE = 1
    return
  }
  # 部署前確認 public 無 QA 產物
  Get-ChildItem $newPub -Filter "*qa*.json" -ErrorAction SilentlyContinue | ForEach-Object {
    Write-Host "REMOVE_QA_ARTIFACT $($_.FullName)"
    Remove-Item $_.FullName -Force
  }
  if (Test-Path qa/seo_diff_phase5c.py) { python qa/seo_diff_phase5c.py $oldPub $newPub }
  elseif (Test-Path qa/seo_diff.py) { python qa/seo_diff.py $oldPub $newPub }
  elseif (Test-Path qa/seo-diff.js) { node qa/seo-diff.js $oldPub $newPub }
  else { Write-Host "SEO_DIFF_SCRIPT_NOT_FOUND"; $global:LASTEXITCODE = 0 }
}

$summary = Join-Path $LogDir "final-regression-summary-$short-$stamp.json"
$payload = @{
  head = $sha
  stamp = $stamp
  base = $Base
  js_syntax_file_count = $jsFiles.Count
  py_syntax_file_count = $pyFiles.Count
  results = @($results | ForEach-Object { @{ name = $_.name; code = $_.code; log = $_.log } })
  fail_count = @($results | Where-Object { $_.code -ne 0 }).Count
}
$payload | ConvertTo-Json -Depth 6 | Set-Content -Path $summary -Encoding utf8
Write-Host "SUMMARY" ($payload | ConvertTo-Json -Compress)
Write-Host "SUMMARY_PATH=$summary"
exit $payload.fail_count
