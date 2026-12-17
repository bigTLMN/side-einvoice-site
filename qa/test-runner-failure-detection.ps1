# 整批執行器故意失敗驗證（四案）。
# a. 套件回傳非零 → runner 非零
# b. 套件 exit 0 但結果 FAIL>0 → runner 非零
# c. 結果統計缺少 → runner 非零
# d. 全部正常對照 → runner 0
#
# 注意：過程訊息用 Write-Host（不進函式回傳管線）；最終 TOTAL／RESULT 用 Write-Output
# 供 run-final-regression.ps1 解析。
param(
  [string]$LogDir = "D:\side-einvoice-phase5c-artifacts\final-20261217\p1fix\logs"
)
$ErrorActionPreference = "Continue"
$runner = Join-Path $PSScriptRoot "run-final-regression.ps1"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$cases = [System.Collections.Generic.List[object]]::new()

function Invoke-ProbeCase {
  param(
    [string]$Id,
    [string]$Behavior,
    [int]$ExpectRunnerExit,
    [string]$SuiteName
  )
  $log = Join-Path $LogDir "final-runner-probe-$Id-$stamp.log"
  $output = & powershell -NoProfile -File $runner -ProbeMode -ProbeSuiteName $SuiteName -ProbeBehavior $Behavior -LogDir $LogDir -Base "http://127.0.0.1:0" 2>&1 | ForEach-Object { "$_" }
  $code = $LASTEXITCODE
  $output | Set-Content -Path $log -Encoding utf8
  $ok = ($code -eq $ExpectRunnerExit)
  $status = if ($ok) { "PASS" } else { "FAIL" }
  Write-Host "$status case=$Id behavior=$Behavior runner_exit=$code expect=$ExpectRunnerExit"
  foreach ($line in $output) { Write-Host "  | $line" }
  # 只回傳物件，勿 Write-Output 其他東西（會污染呼叫端 $cases）
  return [pscustomobject]@{
    id = $Id
    behavior = $Behavior
    runner_exit = $code
    expect = $ExpectRunnerExit
    status = $status
    log = $log
  }
}

$cases.Add((Invoke-ProbeCase -Id "a-nonzero-exit" -Behavior "nonzero-exit" -ExpectRunnerExit 1 -SuiteName "probe-nonzero")) | Out-Null
$cases.Add((Invoke-ProbeCase -Id "b-exit0-with-fail" -Behavior "exit0-with-fail" -ExpectRunnerExit 1 -SuiteName "probe-fail-stats")) | Out-Null
$cases.Add((Invoke-ProbeCase -Id "c-missing-stats" -Behavior "missing-stats" -ExpectRunnerExit 1 -SuiteName "probe-missing-stats")) | Out-Null

$allPassLog = Join-Path $LogDir "final-runner-probe-d-all-pass-$stamp.log"
$allPassOut = & powershell -NoProfile -File $runner -ProbeMode -ProbeSuiteName "probe-all-pass" -ProbeBehavior "all-pass" -LogDir $LogDir -Base "http://127.0.0.1:0" 2>&1 | ForEach-Object { "$_" }
$allPassCode = $LASTEXITCODE
$allPassOut | Set-Content -Path $allPassLog -Encoding utf8
$dOk = ($allPassCode -eq 0)
$dStatus = if ($dOk) { "PASS" } else { "FAIL" }
Write-Host "$dStatus case=d-all-pass behavior=all-pass runner_exit=$allPassCode expect=0"
$cases.Add([pscustomobject]@{
  id = "d-all-pass"
  behavior = "all-pass"
  runner_exit = $allPassCode
  expect = 0
  status = $dStatus
  log = $allPassLog
}) | Out-Null

$failed = @($cases | Where-Object { $_.status -ne "PASS" }).Count
# 供父執行器解析的結構化結果（唯一進 stdout 的統計）
Write-Output "TOTAL $($cases.Count) PASS $($cases.Count - $failed) FAIL $failed"
foreach ($c in $cases) {
  Write-Output "RESULT $($c.status) $($c.id) runner_exit=$($c.runner_exit) expect=$($c.expect)"
}
exit $(if ($failed -gt 0) { 1 } else { 0 })
