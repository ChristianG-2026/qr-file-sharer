$ErrorActionPreference = "Stop"

Set-Location -LiteralPath $PSScriptRoot
py -3.12 -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

py -3.12 -m PyInstaller `
  --noconfirm `
  --clean `
  --onefile `
  --windowed `
  --collect-all tkinterdnd2 `
  --icon "qr_file_sharer_icon.ico" `
  --add-data "qr_file_sharer_icon.ico;." `
  --name "QR File Sharer" `
  "qr_file_sharer_gui.py"

if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "Build complete: dist\QR File Sharer.exe"
