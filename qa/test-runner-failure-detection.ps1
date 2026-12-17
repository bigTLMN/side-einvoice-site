# Intentional failure tests run the same Run-Step, Invoke-SeoDiff and
# regression_result.py as the ordinary regression, in child processes.
param(
  [string]$LogDir = "D:\side-einvoice-phase5c-artifacts\final-20261217\p1fix-codex\logs",
  [string]$QaJsonDir = "D:\side-einvoice-phase5c-artifacts\final-20261217\p1fix-codex\qa-json"
)
$ErrorActionPreference = "Continue"
$runner = Join-Path $PSScriptRoot "run-final-regression.ps1"
$engine = (Get-Process -Id $PID).Path
New-Item -ItemType Directory -Force -Path $LogDir, $QaJsonDir | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss-fff"
$head = (git rev-parse HEAD).Trim()
$cases = [System.Collections.Generic.List[object]]::new()

function Invoke-ProbeCase {
  param(
    [string]$Id, [string]$Behavior, [int]$ExpectRunnerExit,
    [string]$ExpectedReason = ""
  )
  $log = Join-Path $LogDir "final-runner-probe-$Id-$stamp.log"
  $suite = "probe-$Id"
  $output = & $engine -NoProfile -File $runner -ProbeMode -ProbeSuiteName $suite -ProbeBehavior $Behavior -LogDir $LogDir -QaJsonDir $QaJsonDir -Base "http://127.0.0.1:0" 2>&1 | ForEach-Object { "$_" }
  $code = $LASTEXITCODE
  $output | Set-Content -Path $log -Encoding utf8
  $ok = $false
  $reason = ""
  try {
    $summaryLines = @($output | Where-Object { $_ -like "SUMMARY_PATH=*" })
    if ($summaryLines.Count -ne 1) { throw "no unique probe summary path" }
    $summaryPath = $summaryLines[0].Substring("SUMMARY_PATH=".Length)
    $summary = Get-Content -LiteralPath $summaryPath -Raw -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
    $rows = @($summary.results)
    $wantVerdict = if ($ExpectRunnerExit -eq 0) { "PASS" } else { "FAIL" }
    if ($rows.Count -ne 1) { throw "unexpected probe result count" }
    $reason = [string]$rows[0].reason
    $wantFailCount = if ($ExpectRunnerExit -eq 0) { 0 } else { 1 }
    $ok = ($code -eq $ExpectRunnerExit) -and ($summary.runner_exit -eq $ExpectRunnerExit) -and
          ($summary.head -eq $head) -and ($summary.probe_behavior -eq $Behavior) -and
          ($summary.fail_count -eq $wantFailCount) -and ($rows[0].name -eq $suite) -and
          ($rows[0].verdict -eq $wantVerdict) -and
          (($ExpectRunnerExit -eq 0 -and $rows[0].code -eq 0 -and -not $reason) -or
           ($ExpectRunnerExit -ne 0 -and $rows[0].code -ne 0 -and $reason.Contains($ExpectedReason)))
  } catch {
    $reason = "probe evidence invalid: $_"
  }
  $status = if ($ok) { "PASS" } else { "FAIL" }
  Write-Host "$status case=$Id behavior=$Behavior runner_exit=$code expect=$ExpectRunnerExit reason=$reason"
  foreach ($line in $output) { Write-Host "  | $line" }
  return [pscustomobject]@{
    id=$Id; behavior=$Behavior; runner_exit=$code; expect=$ExpectRunnerExit
    status=$status; reason=$reason; log=$log
  }
}

$cases.Add((Invoke-ProbeCase "a-nonzero-exit" "nonzero-exit" 1 "exit_code=1")) | Out-Null
$cases.Add((Invoke-ProbeCase "b-exit0-with-fail" "exit0-with-fail" 1 "FAIL=1")) | Out-Null
$cases.Add((Invoke-ProbeCase "c-missing-stats" "missing-stats" 1 "missing or malformed TOTAL")) | Out-Null
$cases.Add((Invoke-ProbeCase "d-all-pass" "all-pass" 0)) | Out-Null
$cases.Add((Invoke-ProbeCase "e-misleading-ok" "misleading-ok" 1 "missing or malformed TOTAL")) | Out-Null
$cases.Add((Invoke-ProbeCase "f-malformed-stats" "malformed-stats" 1 "missing or malformed TOTAL")) | Out-Null
$cases.Add((Invoke-ProbeCase "g-inconsistent-stats" "inconsistent-stats" 1 "inconsistent TOTAL")) | Out-Null
$cases.Add((Invoke-ProbeCase "h-missing-result-file" "missing-result-file" 1 "probe-missing-")) | Out-Null
$cases.Add((Invoke-ProbeCase "i-seo-missing-script" "seo-missing-script" 1 "missing or malformed SEO verdict")) | Out-Null
$cases.Add((Invoke-ProbeCase "j-seo-missing-output" "seo-missing-output" 1 "missing or malformed SEO verdict")) | Out-Null

$failed = @($cases | Where-Object { $_.status -ne "PASS" }).Count
Write-Output "TOTAL $($cases.Count) PASS $($cases.Count - $failed) FAIL $failed"
foreach ($c in $cases) {
  Write-Output "RESULT $($c.status) $($c.id) runner_exit=$($c.runner_exit) expect=$($c.expect) reason=$($c.reason)"
}
exit $(if ($failed -gt 0) { 1 } else { 0 })
