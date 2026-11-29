param([ValidateSet('Standard','FullML','Chronos','Timestral','TimesFM','FineTune')][string]$Profile='Standard')
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
if (!(Test-Path '.venv\Scripts\python.exe')) { python -m venv .venv; if ($LASTEXITCODE -ne 0) { exit 1 } }
$py='.venv\Scripts\python.exe'
& $py -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { exit 1 }
if ($Profile -ne 'Standard') {
  & $py -m pip install -r requirements-desktop-ml.txt
  if ($LASTEXITCODE -ne 0) { exit 1 }
}
$optional = @{Chronos='requirements-chronos.txt';Timestral='requirements-timestral.txt';TimesFM='requirements-timesfm.txt';FineTune='requirements-finetune.txt'}
if ($optional.ContainsKey($Profile)) {
  & $py -m pip install -r $optional[$Profile]
  if ($LASTEXITCODE -ne 0) { exit 1 }
}
Write-Host 'Setup complete. Model weights are not automatically downloaded. Run start-windows.ps1.'
