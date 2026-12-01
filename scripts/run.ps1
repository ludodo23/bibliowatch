$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
New-Item -ItemType Directory -Force data | Out-Null
& .\.venv\Scripts\python.exe -m bibliowatch.cli run *>> data\scheduler.log
exit $LASTEXITCODE
