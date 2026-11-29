Set-Location $PSScriptRoot
if (!(Test-Path '.venv\Scripts\python.exe')) { python -m venv .venv; if ($LASTEXITCODE -ne 0) { exit 1 }; & .venv\Scripts\python.exe -m pip install -r requirements.txt; if ($LASTEXITCODE -ne 0) { exit 1 } }
& .venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
