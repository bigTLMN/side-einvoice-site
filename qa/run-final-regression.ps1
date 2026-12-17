# Phase 5C Final — full regression on RELEASE_CANDIDATE_SHA.
# Usage: . .\qa\write-utf8-log.ps1; .\qa\run-final-regression.ps1 -Base http://127.0.0.1:PORT
param(
  [string]$Base = "http://127.0.0.1:8820",
  [string]$LogDir = "D:\side-einvoice-phase5c-artifacts\final-20261217\p1fix-codex\logs",
  [string]$QaJsonDir = "D:\side-einvoice-phase5c-artifacts\final-20261217\p1fix-codex\qa-json",
  # 故意失敗測試模式：傳入假探針套件定義（供 test-runner-failure-detection.ps1 使用）
  [switch]$ProbeMode,
  [string]$ProbeSuiteName = "",
  [ValidateSet("", "nonzero-exit", "exit0-with-fail", "missing-stats", "all-pass", "misleading-ok", "malformed-stats", "inconsistent-stats", "missing-result-file", "seo-missing-script", "seo-missing-output")]
  [string]$ProbeBehavior = ""
)
$ErrorActionPreference = "Continue"
$env:PYTHONUTF8 = "1"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [Console]::OutputEncoding
. "$PSScriptRoot\write-utf8-log.ps1"
New-Item -ItemType Directory -Force -Path $LogDir, $QaJsonDir | Out-Null
$sha = (git rev-parse HEAD).Trim()
$short = $sha.Substring(0, 12)
$stamp = Get-Date -Format "yyyyMMdd-HHmmss-fff"

# One parser for normal QA and ProbeMode, independently testable in Python.
function Get-LogVerdict {
  param(
    [int]$ExitCode,
    [string]$LogPath,
    [string]$Suite,
    [string]$Contract = "",
    [string]$ResultPath = ""
  )
  $argList = @(
    (Join-Path $PSScriptRoot "regression_result.py"),
    "--suite", $Suite, "--log", $LogPath, "--exit-code", "$ExitCode",
    "--head", $sha, "--base", $Base
  )
  if ($Contract) { $argList += @("--contract", $Contract) }
  if ($ResultPath) { $argList += @("--result-file", $ResultPath) }
  try {
    $parsed = & python @argList 2>&1 | ForEach-Object { "$_" }
    if ($LASTEXITCODE -ne 0) { throw "result parser exited $LASTEXITCODE" }
    $judge = ($parsed -join ([Environment]::NewLine)) | ConvertFrom-Json -ErrorAction Stop
    if ($judge.verdict -notin @("PASS", "FAIL") -or $null -eq $judge.stats) {
      throw "result parser returned invalid verdict"
    }
    return $judge
  } catch {
    return [pscustomobject]@{
      verdict = "FAIL"
      reasons = @("result parser failed: $_")
      stats = [pscustomobject]@{pass=$null;fail=$null;partial=$null;not_tested=$null;total=$null;parsed=$false}
    }
  }
}

# Shared by production regression and the intentional missing-script probe.
# Never fall back to an older SEO check which lacks the required contract.
function Invoke-SeoDiff {
  param([string]$OldPublic, [string]$NewPublic, [string]$WrapperPath)
  if (-not (Test-Path -LiteralPath $WrapperPath -PathType Leaf)) {
    Write-Output "SEO_DIFF_SCRIPT_NOT_FOUND $WrapperPath"
    $global:LASTEXITCODE = 1
    return
  }
  if (-not (Test-Path -LiteralPath $OldPublic -PathType Container)) {
    Write-Output "SEO_OLD_PUBLIC_MISSING $OldPublic"
    $global:LASTEXITCODE = 1
    return
  }
  if (-not (Test-Path -LiteralPath $NewPublic -PathType Container)) {
    Write-Output "SEO_NEW_PUBLIC_MISSING $NewPublic"
    $global:LASTEXITCODE = 1
    return
  }
  & python $WrapperPath $OldPublic $NewPublic
  $global:LASTEXITCODE = $LASTEXITCODE
}

function Run-Step {
  param(
    [string]$Name,
    [scriptblock]$Block,
    [string]$Contract = "",
    [string]$ResultPath = ""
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
    # A stale file must never be reused. Each run uses a timestamped path.
    if ($ResultPath -and (Test-Path -LiteralPath $ResultPath)) {
      throw "result path already exists: $ResultPath"
    }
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

  $judge = Get-LogVerdict -ExitCode $code -LogPath $log -Suite $Name -Contract $Contract -ResultPath $ResultPath
  if ($judge.verdict -eq "FAIL" -and $code -eq 0) {
    # 結果有 FAIL 或統計缺失：強制視為失敗
    $code = 1
    Write-Utf8Log -Path $log -Text "RUNNER_OVERRIDE_EXIT=1 reasons=$($judge.reasons -join '; ')" -Append
  }
  return [pscustomobject]@{
    name = $Name
    code = $code
    log = $log
    result_path = $ResultPath
    pass = $judge.stats.pass
    fail = $judge.stats.fail
    not_tested = $judge.stats.not_tested
    partial = $judge.stats.partial
    total = $judge.stats.total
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
    } -Contract "total"
  } elseif ($ProbeBehavior -eq "exit0-with-fail") {
    $results += Run-Step $ProbeSuiteName {
      Write-Output "SUITE $ProbeSuiteName"
      Write-Output "TOTAL 2 PASS 1 FAIL 1"
      $global:LASTEXITCODE = 0
    } -Contract "total"
  } elseif ($ProbeBehavior -eq "missing-stats") {
    $results += Run-Step $ProbeSuiteName {
      Write-Output "SUITE $ProbeSuiteName"
      Write-Output "running without stats line"
      $global:LASTEXITCODE = 0
    } -Contract "total"
  } elseif ($ProbeBehavior -eq "all-pass") {
    $results += Run-Step $ProbeSuiteName {
      Write-Output "SUITE $ProbeSuiteName"
      Write-Output "TOTAL 1 PASS 1 FAIL 0 PARTIAL 0 NOT_TESTED 0"
      $global:LASTEXITCODE = 0
    } -Contract "total"
  } elseif ($ProbeBehavior -eq "misleading-ok") {
    $results += Run-Step $ProbeSuiteName {
      Write-Output "OK"
      Write-Output "did not finish"
      $global:LASTEXITCODE = 0
    } -Contract "total"
  } elseif ($ProbeBehavior -eq "malformed-stats") {
    $results += Run-Step $ProbeSuiteName {
      Write-Output "TOTAL 2 PASS 2 FAIL 0 malformed"
      $global:LASTEXITCODE = 0
    } -Contract "total"
  } elseif ($ProbeBehavior -eq "inconsistent-stats") {
    $results += Run-Step $ProbeSuiteName {
      Write-Output "TOTAL 2 PASS 1 FAIL 0"
      $global:LASTEXITCODE = 0
    } -Contract "total"
  } elseif ($ProbeBehavior -eq "missing-result-file") {
    $missingResult = Join-Path $QaJsonDir "probe-missing-$stamp.json"
    $results += Run-Step $ProbeSuiteName {
      Write-Output "TOTAL 1 PASS 1 FAIL 0"
      $global:LASTEXITCODE = 0
    } -Contract "total" -ResultPath $missingResult
  } elseif ($ProbeBehavior -eq "seo-missing-script") {
    $missingScript = Join-Path $QaJsonDir "probe-missing-seo-$stamp.py"
    $results += Run-Step $ProbeSuiteName {
      Invoke-SeoDiff -OldPublic $QaJsonDir -NewPublic $QaJsonDir -WrapperPath $missingScript
    } -Contract "seo"
  } elseif ($ProbeBehavior -eq "seo-missing-output") {
    $results += Run-Step $ProbeSuiteName {
      Write-Output "SEO started but no valid result"
      $global:LASTEXITCODE = 0
    } -Contract "seo"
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
        name = $_.name; code = $_.code; log = $_.log; result_path = $_.result_path
        pass = $_.pass; fail = $_.fail; not_tested = $_.not_tested; partial = $_.partial; total = $_.total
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
$env:P5CQA_OUT = Join-Path $QaJsonDir "p5cqa-$short-$stamp.json"
$env:P5AQA_OUT = Join-Path $QaJsonDir "p5aqa-$short-$stamp.json"
$env:P5BQA_OUT = Join-Path $QaJsonDir "p5bqa-$short-$stamp.json"
$env:OUT = Join-Path $QaJsonDir "p3qa-$short.json"
$env:PUB = Join-Path (Get-Location).Path "public"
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
  python -c "import sys, unittest; suite=unittest.defaultTestLoader.loadTestsFromName('qa.test_validate_api_error_codes'); r=unittest.TextTestRunner(stream=sys.stdout).run(suite); sys.exit(0 if r.wasSuccessful() else 1)"
  $global:LASTEXITCODE = $LASTEXITCODE
}
$results += Run-Step "tool-core-test" { node qa/tool-core-test.js; $global:LASTEXITCODE = $LASTEXITCODE }
$results += Run-Step "padding-boundary" { node qa/padding-boundary-test.js; $global:LASTEXITCODE = $LASTEXITCODE }
$results += Run-Step "ndnf-padding-compat" { node qa/ndnf-padding-compat-test.js; $global:LASTEXITCODE = $LASTEXITCODE }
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
    if ($LASTEXITCODE -ne 0) { $fail++; Write-Output "SYNTAX_FAIL $f" }
  }
  Write-Output "TOTAL $($jsFiles.Count) PASS $($jsFiles.Count - $fail) FAIL $fail"
  $global:LASTEXITCODE = $(if ($fail -gt 0) { 1 } else { 0 })
}
$results += Run-Step "py-syntax" {
  $fail = 0
  Write-Output "PY_FILES=$($pyFiles.Count)"
  Write-Output "EXCLUDE=node_modules,public"
  Write-Output "PY_FILE_LIST_BEGIN"
  foreach ($f in $pyFiles) { Write-Output "PY_FILE $f" }
  Write-Output "PY_FILE_LIST_END"
  foreach ($f in $pyFiles) {
    python -m py_compile $f
    if ($LASTEXITCODE -ne 0) { $fail++; Write-Output "SYNTAX_FAIL $f" }
  }
  Write-Output "TOTAL $($pyFiles.Count) PASS $($pyFiles.Count - $fail) FAIL $fail"
  $global:LASTEXITCODE = $(if ($fail -gt 0) { 1 } else { 0 })
}
$p3out = Join-Path $QaJsonDir "p3qa-$short-$stamp.json"
$p4out = Join-Path $QaJsonDir "p4qa-$short-$stamp.json"
$p4fout = Join-Path $QaJsonDir "p4fqa-$short-$stamp.json"
$heroOut = Join-Path $QaJsonDir "qa-hero-$short-$stamp"
$heroJson = Join-Path $heroOut "qa-results.json"
$results += Run-Step "p3qa" { $env:OUT = $p3out; node qa/p3qa.js; $global:LASTEXITCODE = $LASTEXITCODE } -ResultPath $p3out
$results += Run-Step "p4qa" { $env:OUT = $p4out; node qa/p4qa.js; $global:LASTEXITCODE = $LASTEXITCODE } -ResultPath $p4out
$results += Run-Step "p4fqa" { $env:OUT = $p4fout; node qa/p4fqa.js; $global:LASTEXITCODE = $LASTEXITCODE } -ResultPath $p4fout
$results += Run-Step "qa-hero" { $env:OUT = $heroOut; New-Item -ItemType Directory -Force -Path $env:OUT | Out-Null; node qa/qa.js; $global:LASTEXITCODE = $LASTEXITCODE } -ResultPath $heroJson
$results += Run-Step "p5aqa" { $env:OUT = $env:P5AQA_OUT; node qa/p5aqa.js; $global:LASTEXITCODE = $LASTEXITCODE } -ResultPath $env:P5AQA_OUT
$results += Run-Step "p5bqa" { $env:OUT = $env:P5BQA_OUT; node qa/p5bqa.js; $global:LASTEXITCODE = $LASTEXITCODE } -ResultPath $env:P5BQA_OUT
$results += Run-Step "p5cqa" { node qa/p5cqa.js; $global:LASTEXITCODE = $LASTEXITCODE } -ResultPath $env:P5CQA_OUT
$results += Run-Step "seo-diff" {
  $oldPub = if ($env:SEO_OLD_PUBLIC) { $env:SEO_OLD_PUBLIC } else { "D:\side-einvoice-phase5c-artifacts\seo-baseline-5b703a8\public" }
  $newPub = Join-Path (Get-Location).Path "public"
  Get-ChildItem $newPub -Filter "*qa*.json" -ErrorAction SilentlyContinue | ForEach-Object {
    Write-Output "REMOVE_QA_ARTIFACT $($_.FullName)"
    Remove-Item $_.FullName -Force
  }
  Invoke-SeoDiff -OldPublic $oldPub -NewPublic $newPub -WrapperPath (Join-Path $PSScriptRoot "seo_diff_phase5c.py")
}
$results += Run-Step "seo-diff-selftest" {
  python qa/test_seo_diff_phase5c.py; $global:LASTEXITCODE = $LASTEXITCODE
}
$results += Run-Step "result-parser-selftest" {
  python qa/test_regression_result.py; $global:LASTEXITCODE = $LASTEXITCODE
}
$results += Run-Step "runner-failure-selftest" {
  & "$PSScriptRoot\test-runner-failure-detection.ps1" -LogDir $LogDir -QaJsonDir $QaJsonDir
  $global:LASTEXITCODE = $LASTEXITCODE
}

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
      result_path = $_.result_path
      pass = $_.pass
      fail = $_.fail
      not_tested = $_.not_tested
      partial = $_.partial
      total = $_.total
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
