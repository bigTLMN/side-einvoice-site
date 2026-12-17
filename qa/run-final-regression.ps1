# Phase 5C Final — full regression on RELEASE_CANDIDATE_SHA.
# Usage: . .\qa\write-utf8-log.ps1; .\qa\run-final-regression.ps1 -Base http://127.0.0.1:PORT
param(
  [string]$Base = "http://127.0.0.1:8820",
  [string]$LogDir = "D:\side-einvoice-phase5c-artifacts\final-20261217\p1fix\logs",
  [string]$QaJsonDir = "D:\side-einvoice-phase5c-artifacts\final-20261217\p1fix\qa-json",
  # 故意失敗測試模式：傳入假探針套件定義（供 test-runner-failure-detection.ps1 使用）
  [switch]$ProbeMode,
  [string]$ProbeSuiteName = "",
  [ValidateSet("", "nonzero-exit", "exit0-with-fail", "missing-stats", "all-pass")]
  [string]$ProbeBehavior = ""
)
$ErrorActionPreference = "Continue"
. "$PSScriptRoot\write-utf8-log.ps1"
New-Item -ItemType Directory -Force -Path $LogDir, $QaJsonDir | Out-Null
$sha = (git rev-parse HEAD).Trim()
$short = $sha.Substring(0, 12)
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"

function Parse-SuiteStats {
  param([string[]]$Lines)
  $pass = $null; $fail = $null; $partial = $null; $notTested = $null; $total = $null
  $parsed = $false
  foreach ($line in $Lines) {
    # TOTAL N PASS A FAIL B [PARTIAL C] [NOT_TESTED D]
    if ($line -match 'TOTAL\s+(\d+)\s+PASS\s+(\d+)\s+FAIL\s+(\d+)(?:\s+PARTIAL\s+(\d+))?(?:\s+NOT_TESTED\s+(\d+))?') {
      $total = [int]$Matches[1]
      $pass = [int]$Matches[2]
      $fail = [int]$Matches[3]
      if ($Matches[4]) { $partial = [int]$Matches[4] } else { $partial = 0 }
      if ($Matches[5]) { $notTested = [int]$Matches[5] } else { $notTested = 0 }
      $parsed = $true
    }
    # TOTAL FAIL N  (ndnf / some node tests)
    elseif ($line -match 'TOTAL\s+FAIL\s+(\d+)') {
      $fail = [int]$Matches[1]
      $pass = $null
      $total = $null
      $partial = 0
      $notTested = 0
      $parsed = $true
    }
    # Summary: FAIL=N / total=M  (p5aqa)
    elseif ($line -match 'Summary:\s*FAIL=(\d+)\s*/\s*total=(\d+)') {
      $fail = [int]$Matches[1]
      $total = [int]$Matches[2]
      $pass = $total - $fail
      $partial = 0
      $notTested = 0
      $parsed = $true
    }
    # Wrote ... PASS=A FAIL=B [PARTIAL=C] [NOT_TESTED=D]  (p5cqa)
    elseif ($line -match 'Wrote\s+.+\sPASS=(\d+)\s+FAIL=(\d+)(?:\s+PARTIAL=(\d+))?(?:\s+NOT_TESTED=(\d+))?') {
      $pass = [int]$Matches[1]
      $fail = [int]$Matches[2]
      if ($Matches[3]) { $partial = [int]$Matches[3] } else { $partial = 0 }
      if ($Matches[4]) { $notTested = [int]$Matches[4] } else { $notTested = 0 }
      $total = $pass + $fail + $partial + $notTested
      $parsed = $true
    }
    # Wrote ... FAIL=N  (p5bqa)
    elseif ($line -match 'Wrote\s+\S+\s+FAIL=(\d+)') {
      $fail = [int]$Matches[1]
      if ($null -eq $pass) { $pass = 0 }
      $partial = 0
      $notTested = 0
      $parsed = $true
    }
    # ALL PASS / unittest OK style
    elseif ($line -match '^(OK|ALL PASS)\b' -or $line -match '\bPASS\b.*\b0\s+FAIL\b') {
      if (-not $parsed) {
        $fail = 0; $pass = 1; $total = 1; $partial = 0; $notTested = 0; $parsed = $true
      }
    }
  }
  return [pscustomobject]@{
    parsed = $parsed
    total = $total
    pass = $pass
    fail = $fail
    partial = $partial
    not_tested = $notTested
  }
}

function Get-LogVerdict {
  param(
    [int]$ExitCode,
    [string]$LogPath,
    [string[]]$OutputLines,
    [bool]$RequireStats
  )
  $reasons = @()
  $logText = if (Test-Path $LogPath) { [System.IO.File]::ReadAllText($LogPath, [System.Text.UTF8Encoding]::new($false)) } else { "" }
  if ($logText -notmatch '(?m)^EXIT_CODE=') { $reasons += "log missing EXIT_CODE" }
  if ($logText -notmatch '(?m)^END=') { $reasons += "log missing END" }
  if ($logText -notmatch '(?m)^HEAD=') { $reasons += "log missing HEAD" }
  if ($ExitCode -ne 0) { $reasons += "exit_code=$ExitCode" }

  # 若管線未捕捉到 stats（例如子腳本 Write-Host），回退解析 log 全文
  $stats = Parse-SuiteStats -Lines $OutputLines
  if (-not $stats.parsed -and $logText) {
    $stats = Parse-SuiteStats -Lines ($logText -split "`r?`n")
  }
  if ($RequireStats) {
    if (-not $stats.parsed) {
      $reasons += "missing or unparsable RESULT stats"
    } elseif ($null -ne $stats.fail -and $stats.fail -gt 0) {
      $reasons += "FAIL=$($stats.fail)"
    }
  } else {
    # build/syntax 等：若有解析到 FAIL>0 也算
    if ($stats.parsed -and $null -ne $stats.fail -and $stats.fail -gt 0) {
      $reasons += "FAIL=$($stats.fail)"
    }
  }

  $verdict = if ($reasons.Count -eq 0) { "PASS" } else { "FAIL" }
  return [pscustomobject]@{
    verdict = $verdict
    reasons = $reasons
    stats = $stats
  }
}

function Run-Step {
  param(
    [string]$Name,
    [scriptblock]$Block,
    [bool]$RequireStats = $false
  )
  $log = Join-Path $LogDir "final-$Name-$short-$stamp.log"
  Write-Utf8Log -Path $log -Text "HEAD=$sha" -Append:$false
  Write-Utf8Log -Path $log -Text "SUITE=$Name" -Append
  Write-Utf8Log -Path $log -Text "BASE=$Base" -Append
  Write-Utf8Log -Path $log -Text "START=$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" -Append
  Write-Host "=== $Name ==="
  $code = 0
  $output = @()
  $global:LASTEXITCODE = 0
  try {
    $output = @(& $Block 2>&1 | ForEach-Object { "$_" })
    foreach ($line in $output) { Write-Utf8Log -Path $log -Text $line -Append; Write-Host $line }
    # 管線後 LASTEXITCODE 可能被 ForEach-Object 蓋掉；步驟內應寫入 $global:LASTEXITCODE
    if ($null -ne $global:LASTEXITCODE) { $code = [int]$global:LASTEXITCODE }
    elseif ($null -ne $LASTEXITCODE) { $code = [int]$LASTEXITCODE }
  } catch {
    Write-Utf8Log -Path $log -Text ("EXCEPTION: " + $_) -Append
    $code = 1
    $output += "EXCEPTION: $_"
  }
  Write-Utf8Log -Path $log -Text "EXIT_CODE=$code" -Append
  Write-Utf8Log -Path $log -Text "END=$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" -Append

  $judge = Get-LogVerdict -ExitCode $code -LogPath $log -OutputLines $output -RequireStats:$RequireStats
  if ($judge.verdict -eq "FAIL" -and $code -eq 0) {
    # 結果有 FAIL 或統計缺失：強制視為失敗
    $code = 1
    Write-Utf8Log -Path $log -Text "RUNNER_OVERRIDE_EXIT=1 reasons=$($judge.reasons -join '; ')" -Append
  }
  return [pscustomobject]@{
    name = $Name
    code = $code
    log = $log
    pass = $judge.stats.pass
    fail = $judge.stats.fail
    not_tested = $judge.stats.not_tested
    partial = $judge.stats.partial
    stats_parsed = $judge.stats.parsed
    verdict = $judge.verdict
    reason = ($judge.reasons -join "; ")
  }
}

# --- Probe mode: only run synthetic suites for intentional-failure validation ---
if ($ProbeMode) {
  $results = @()
  if ($ProbeBehavior -eq "nonzero-exit") {
    $results += Run-Step $ProbeSuiteName {
      Write-Output "SUITE $ProbeSuiteName"
      Write-Output "TOTAL 1 PASS 0 FAIL 1"
      $global:LASTEXITCODE = 1
    } -RequireStats $true
  } elseif ($ProbeBehavior -eq "exit0-with-fail") {
    $results += Run-Step $ProbeSuiteName {
      Write-Output "SUITE $ProbeSuiteName"
      Write-Output "TOTAL 2 PASS 1 FAIL 1"
      $global:LASTEXITCODE = 0
    } -RequireStats $true
  } elseif ($ProbeBehavior -eq "missing-stats") {
    $results += Run-Step $ProbeSuiteName {
      Write-Output "SUITE $ProbeSuiteName"
      Write-Output "running without stats line"
      $global:LASTEXITCODE = 0
    } -RequireStats $true
  } elseif ($ProbeBehavior -eq "all-pass") {
    $results += Run-Step $ProbeSuiteName {
      Write-Output "SUITE $ProbeSuiteName"
      Write-Output "TOTAL 1 PASS 1 FAIL 0 PARTIAL 0 NOT_TESTED 0"
      $global:LASTEXITCODE = 0
    } -RequireStats $true
  } else {
    Write-Error "ProbeMode requires -ProbeBehavior"
    exit 2
  }
  $failCount = @($results | Where-Object { $_.verdict -eq "FAIL" -or $_.code -ne 0 }).Count
  $summary = Join-Path $LogDir "final-regression-summary-probe-$ProbeBehavior-$short-$stamp.json"
  $payload = @{
    head = $sha
    stamp = $stamp
    base = $Base
    probe_mode = $true
    probe_behavior = $ProbeBehavior
    results = @($results | ForEach-Object {
      @{
        name = $_.name; code = $_.code; log = $_.log
        pass = $_.pass; fail = $_.fail; not_tested = $_.not_tested; partial = $_.partial
        stats_parsed = $_.stats_parsed; verdict = $_.verdict; reason = $_.reason
      }
    })
    fail_count = $failCount
    runner_exit = $(if ($failCount -gt 0) { 1 } else { 0 })
  }
  $payload | ConvertTo-Json -Depth 6 | Set-Content -Path $summary -Encoding utf8
  Write-Host "SUMMARY_PATH=$summary"
  Write-Host "RUNNER_EXIT=$($payload.runner_exit)"
  exit $payload.runner_exit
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
$results += Run-Step "build-check" { python build.py --check; $global:LASTEXITCODE = $LASTEXITCODE }
$results += Run-Step "build" { python build.py; $global:LASTEXITCODE = $LASTEXITCODE; if (Test-Path public\p5aqa.json) { Remove-Item public\p5aqa.json -Force }; if (Test-Path public\p5bqa.json) { Remove-Item public\p5bqa.json -Force }; Get-ChildItem public -Filter '*qa*.json' -ErrorAction SilentlyContinue | ForEach-Object { Write-Output "WARN leftover $($_.Name)" } }
$results += Run-Step "validate-api-error-codes" {
  python qa/validate_api_error_codes.py
  if ($LASTEXITCODE -ne 0) { $global:LASTEXITCODE = $LASTEXITCODE; return }
  python -m unittest qa.test_validate_api_error_codes
  $global:LASTEXITCODE = $LASTEXITCODE
} -RequireStats $false
$results += Run-Step "tool-core-test" { node qa/tool-core-test.js; $global:LASTEXITCODE = $LASTEXITCODE } -RequireStats $true
$results += Run-Step "padding-boundary" { node qa/padding-boundary-test.js; $global:LASTEXITCODE = $LASTEXITCODE } -RequireStats $true
$results += Run-Step "ndnf-padding-compat" { node qa/ndnf-padding-compat-test.js; $global:LASTEXITCODE = $LASTEXITCODE } -RequireStats $true
$results += Run-Step "p5a-crosscheck" { python qa/p5a_crosscheck.py; $global:LASTEXITCODE = $LASTEXITCODE }
$results += Run-Step "p5b-crosscheck" { python qa/p5b_crosscheck.py; $global:LASTEXITCODE = $LASTEXITCODE }
$results += Run-Step "js-syntax" {
  $fail = 0
  Write-Output "JS_FILES=$($jsFiles.Count)"
  Write-Output "JS_FILE_LIST_BEGIN"
  foreach ($f in $jsFiles) { Write-Output "JS_FILE $f" }
  Write-Output "JS_FILE_LIST_END"
  foreach ($f in $jsFiles) {
    node --check $f
    if ($LASTEXITCODE -ne 0) { $fail = 1; Write-Output "SYNTAX_FAIL $f" }
  }
  Write-Output "TOTAL $($jsFiles.Count) PASS $($jsFiles.Count - $fail) FAIL $fail"
  $global:LASTEXITCODE = $fail
} -RequireStats $true
$results += Run-Step "py-syntax" {
  $fail = 0
  Write-Output "PY_FILES=$($pyFiles.Count)"
  Write-Output "EXCLUDE=node_modules,public"
  Write-Output "PY_FILE_LIST_BEGIN"
  foreach ($f in $pyFiles) { Write-Output "PY_FILE $f" }
  Write-Output "PY_FILE_LIST_END"
  foreach ($f in $pyFiles) {
    python -m py_compile $f
    if ($LASTEXITCODE -ne 0) { $fail = 1; Write-Output "SYNTAX_FAIL $f" }
  }
  Write-Output "TOTAL $($pyFiles.Count) PASS $($pyFiles.Count - $fail) FAIL $fail"
  $global:LASTEXITCODE = $fail
} -RequireStats $true
$results += Run-Step "p3qa" { $env:OUT = Join-Path $QaJsonDir "p3qa-$short.json"; node qa/p3qa.js; $global:LASTEXITCODE = $LASTEXITCODE } -RequireStats $true
$results += Run-Step "p4qa" { $env:OUT = Join-Path $QaJsonDir "p4qa-$short.json"; node qa/p4qa.js; $global:LASTEXITCODE = $LASTEXITCODE } -RequireStats $true
$results += Run-Step "p4fqa" { $env:OUT = Join-Path $QaJsonDir "p4fqa-$short.json"; node qa/p4fqa.js; $global:LASTEXITCODE = $LASTEXITCODE } -RequireStats $true
$results += Run-Step "qa-hero" { $env:OUT = Join-Path $QaJsonDir "qa-hero-$short"; New-Item -ItemType Directory -Force -Path $env:OUT | Out-Null; node qa/qa.js; $global:LASTEXITCODE = $LASTEXITCODE } -RequireStats $true
$results += Run-Step "p5aqa" { $env:OUT = $env:P5AQA_OUT; node qa/p5aqa.js; $global:LASTEXITCODE = $LASTEXITCODE } -RequireStats $true
$results += Run-Step "p5bqa" { $env:OUT = $env:P5BQA_OUT; node qa/p5bqa.js; $global:LASTEXITCODE = $LASTEXITCODE } -RequireStats $true
$results += Run-Step "p5cqa" { node qa/p5cqa.js; $global:LASTEXITCODE = $LASTEXITCODE } -RequireStats $true
$results += Run-Step "seo-diff" {
  $oldPub = if ($env:SEO_OLD_PUBLIC) { $env:SEO_OLD_PUBLIC } else { "D:\side-einvoice-phase5c-artifacts\seo-baseline-5b703a8\public" }
  $newPub = (Resolve-Path ".\public").Path
  if (-not (Test-Path $oldPub)) {
    Write-Output "SEO_OLD_PUBLIC_MISSING $oldPub"
    $global:LASTEXITCODE = 1
    return
  }
  Get-ChildItem $newPub -Filter "*qa*.json" -ErrorAction SilentlyContinue | ForEach-Object {
    Write-Output "REMOVE_QA_ARTIFACT $($_.FullName)"
    Remove-Item $_.FullName -Force
  }
  if (Test-Path qa/seo_diff_phase5c.py) { python qa/seo_diff_phase5c.py $oldPub $newPub; $global:LASTEXITCODE = $LASTEXITCODE }
  elseif (Test-Path qa/seo_diff.py) { python qa/seo_diff.py $oldPub $newPub; $global:LASTEXITCODE = $LASTEXITCODE }
  elseif (Test-Path qa/seo-diff.js) { node qa/seo-diff.js $oldPub $newPub; $global:LASTEXITCODE = $LASTEXITCODE }
  else { Write-Output "SEO_DIFF_SCRIPT_NOT_FOUND"; $global:LASTEXITCODE = 0 }
} -RequireStats $false
$results += Run-Step "seo-diff-selftest" {
  python qa/test_seo_diff_phase5c.py; $global:LASTEXITCODE = $LASTEXITCODE
} -RequireStats $true
$results += Run-Step "runner-failure-selftest" {
  & "$PSScriptRoot\test-runner-failure-detection.ps1" -LogDir $LogDir
  $global:LASTEXITCODE = $LASTEXITCODE
} -RequireStats $true

$failCount = @($results | Where-Object { $_.verdict -eq "FAIL" -or $_.code -ne 0 }).Count
$runnerExit = if ($failCount -gt 0) { 1 } else { 0 }
$summary = Join-Path $LogDir "final-regression-summary-$short-$stamp.json"
$payload = @{
  head = $sha
  stamp = $stamp
  base = $Base
  js_syntax_file_count = $jsFiles.Count
  py_syntax_file_count = $pyFiles.Count
  results = @($results | ForEach-Object {
    @{
      name = $_.name
      code = $_.code
      log = $_.log
      pass = $_.pass
      fail = $_.fail
      not_tested = $_.not_tested
      partial = $_.partial
      stats_parsed = $_.stats_parsed
      verdict = $_.verdict
      reason = $_.reason
    }
  })
  fail_count = $failCount
  runner_exit = $runnerExit
}
$payload | ConvertTo-Json -Depth 6 | Set-Content -Path $summary -Encoding utf8
Write-Host "SUMMARY" ($payload | ConvertTo-Json -Compress)
Write-Host "SUMMARY_PATH=$summary"
Write-Host "RUNNER_EXIT=$runnerExit"
exit $runnerExit
