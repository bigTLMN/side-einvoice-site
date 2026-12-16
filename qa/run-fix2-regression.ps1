# Phase 5C fix2 item l — full regression on current HEAD.
# Usage: . .\qa\write-utf8-log.ps1; .\qa\run-fix2-regression.ps1 -Base http://127.0.0.1:8820
param(
  [string]$Base = "http://127.0.0.1:8820",
  [string]$LogDir = "D:\side-einvoice-phase5c-artifacts\logs"
)
$ErrorActionPreference = "Continue"
. "$PSScriptRoot\write-utf8-log.ps1"
$sha = (git rev-parse HEAD).Trim()
$short = $sha.Substring(0, 12)
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
function Run-Step {
  param([string]$Name, [scriptblock]$Block)
  $log = Join-Path $LogDir "fix2-$Name-$short.log"
  Write-Utf8Log -Path $log -Text "HEAD=$sha"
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
  return $code
}

$env:BASE = $Base
$env:P5CQA_OUT = "D:\side-einvoice-phase5c-artifacts\qa-json\p5cqa-fix2-$short.json"
Remove-Item Env:OUT -ErrorAction SilentlyContinue

$results = @()
$results += [pscustomobject]@{ name = "build-check"; code = (Run-Step "build-check" { python build.py --check }) }
$results += [pscustomobject]@{ name = "build"; code = (Run-Step "build" { python build.py }) }
$results += [pscustomobject]@{ name = "validate-api-error-codes"; code = (Run-Step "validate-api-error-codes" { python qa/validate_api_error_codes.py; python -m unittest qa.test_validate_api_error_codes }) }
$results += [pscustomobject]@{ name = "tool-core-test"; code = (Run-Step "tool-core-test" { node qa/tool-core-test.js }) }
$results += [pscustomobject]@{ name = "padding-boundary"; code = (Run-Step "padding-boundary" { node qa/padding-boundary-test.js }) }
$results += [pscustomobject]@{ name = "p5a-crosscheck"; code = (Run-Step "p5a-crosscheck" { python qa/p5a_crosscheck.py }) }
$results += [pscustomobject]@{ name = "p5b-crosscheck"; code = (Run-Step "p5b-crosscheck" { python qa/p5b_crosscheck.py }) }
$results += [pscustomobject]@{ name = "js-syntax"; code = (Run-Step "js-syntax" { node --check static/tool-core.js; node --check static/tool-ui.js; node --check static/app.js; node --check qa/p5cqa.js; node --check qa/lighthouse-batch.js }) }
$results += [pscustomobject]@{ name = "py-syntax"; code = (Run-Step "py-syntax" { python -m py_compile build.py serve.py qa/validate_api_error_codes.py qa/p5a_crosscheck.py qa/p5b_crosscheck.py }) }
$results += [pscustomobject]@{ name = "p3qa"; code = (Run-Step "p3qa" { node qa/p3qa.js }) }
$results += [pscustomobject]@{ name = "p4qa"; code = (Run-Step "p4qa" { node qa/p4qa.js }) }
$results += [pscustomobject]@{ name = "p4fqa"; code = (Run-Step "p4fqa" { node qa/p4fqa.js }) }
$results += [pscustomobject]@{ name = "qa-hero"; code = (Run-Step "qa-hero" { node qa/qa.js }) }
$results += [pscustomobject]@{ name = "p5aqa"; code = (Run-Step "p5aqa" { node qa/p5aqa.js }) }
$results += [pscustomobject]@{ name = "p5bqa"; code = (Run-Step "p5bqa" { node qa/p5bqa.js }) }
$results += [pscustomobject]@{ name = "p5cqa"; code = (Run-Step "p5cqa" { node qa/p5cqa.js }) }
$results += [pscustomobject]@{ name = "seo-diff"; code = (Run-Step "seo-diff" { if (Test-Path qa/seo-diff.js) { node qa/seo-diff.js } elseif (Test-Path qa/seo_diff.py) { python qa/seo_diff.py } else { Write-Host "SEO_DIFF_SCRIPT_NOT_FOUND"; 0 } }) }

$summary = Join-Path $LogDir "fix2-regression-summary-$short.json"
$payload = @{
  head = $sha
  stamp = $stamp
  base = $Base
  results = $results
  fail_count = @($results | Where-Object { $_.code -ne 0 }).Count
}
$payload | ConvertTo-Json -Depth 5 | Set-Content -Path $summary -Encoding utf8
Write-Host "SUMMARY" ($payload | ConvertTo-Json -Compress)
exit $payload.fail_count
