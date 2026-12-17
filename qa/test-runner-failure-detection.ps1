# 整批執行器故意失敗驗證（四案）。
# a. 套件回傳非零 → runner 非零
# b. 套件 exit 0 但結果 FAIL>0 → runner 非零
# c. 結果統計缺少 → runner 非零
# d. 全部正常對照 → runner 0
param(
  [string]$LogDir = "D:\side-einvoice-phase5c-artifacts\final-20261217\p1fix\logs"
)
$ErrorActionPreference = "Continue"
$runner = Join-Path $PSScriptRoot "run-final-regression.ps1"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$cases = @()

function Invoke-ProbeCase {
  param(
    [string]$Id,
    [string]$Behavior,
    [int]$ExpectRunnerExit,
    [string]$SuiteName
  )
  $log = Join-Path $LogDir "final-runner-probe-$Id-$stamp.log"
  $args = @(
    "-NoProfile", "-File", $runner,
    "-ProbeMode",
    "-ProbeSuiteName", $SuiteName,
    "-ProbeBehavior", $Behavior,
    "-LogDir", $LogDir,
    "-Base", "http://127.0.0.1:0"
  )
  $output = & powershell @args 2>&1 | ForEach-Object { "$_" }
  $code = $LASTEXITCODE
  $output | Set-Content -Path $log -Encoding utf8
  $ok = ($code -ne 0 -and $ExpectRunnerExit -ne 0) -or ($code -eq 0 -and $ExpectRunnerExit -eq 0)
  # 更精確：必須等於期望
  $ok = ($code -eq $ExpectRunnerExit)
  $status = if ($ok) { "PASS" } else { "FAIL" }
  Write-Output "$status case=$Id behavior=$Behavior runner_exit=$code expect=$ExpectRunnerExit"
  foreach ($line in $output) { Write-Output "  | $line" }
  return [pscustomobject]@{
    id = $Id
    behavior = $Behavior
    runner_exit = $code
    expect = $ExpectRunnerExit
    status = $status
    log = $log
  }
}

# a / b / c → 非零；d 對照 → 0
$cases += Invoke-ProbeCase -Id "a-nonzero-exit" -Behavior "nonzero-exit" -ExpectRunnerExit 1 -SuiteName "probe-nonzero"
$cases += Invoke-ProbeCase -Id "b-exit0-with-fail" -Behavior "exit0-with-fail" -ExpectRunnerExit 1 -SuiteName "probe-fail-stats"
$cases += Invoke-ProbeCase -Id "c-missing-stats" -Behavior "missing-stats" -ExpectRunnerExit 1 -SuiteName "probe-missing-stats"

# d: 對照 — 直接用 inline 呼叫判定路徑（另開一個全正常 probe）
# 在 runner 內加 all-pass：透過臨時擴充 — 這裡用獨立迷你呼叫
$allPassLog = Join-Path $LogDir "final-runner-probe-d-all-pass-$stamp.log"
$sha = (git rev-parse HEAD).Trim()
. "$PSScriptRoot\write-utf8-log.ps1"
# 重用 runner 的函式：啟動一個一次性的 all-pass ProbeBehavior 需要擴充 runner
# 改為：呼叫一個只含成功 stats 的迷你腳本塊，驗證 Parse 路徑
# 實作：臨時寫入並呼叫 runner 的「成功」行為 — 在下方補 all-pass 到 runner 後呼叫

$allPassOut = & powershell -NoProfile -File $runner -ProbeMode -ProbeSuiteName "probe-all-pass" -ProbeBehavior "all-pass" -LogDir $LogDir -Base "http://127.0.0.1:0" 2>&1 | ForEach-Object { "$_" }
$allPassCode = $LASTEXITCODE
$allPassOut | Set-Content -Path $allPassLog -Encoding utf8
$dOk = ($allPassCode -eq 0)
$dStatus = if ($dOk) { "PASS" } else { "FAIL" }
Write-Output "$dStatus case=d-all-pass behavior=all-pass runner_exit=$allPassCode expect=0"
$cases += [pscustomobject]@{
  id = "d-all-pass"
  behavior = "all-pass"
  runner_exit = $allPassCode
  expect = 0
  status = $dStatus
  log = $allPassLog
}

$failed = @($cases | Where-Object { $_.status -ne "PASS" }).Count
Write-Output "TOTAL $($cases.Count) PASS $($cases.Count - $failed) FAIL $failed"
foreach ($c in $cases) {
  Write-Output "RESULT $($c.status) $($c.id) runner_exit=$($c.runner_exit) expect=$($c.expect)"
}
exit $(if ($failed -gt 0) { 1 } else { 0 })
