$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
  throw "Python 3.11+ bulunamadı."
}
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
  throw "Node.js / npm bulunamadı."
}

Write-Host "Python backend paketleniyor..."
if (-not (Test-Path "backend\.venv")) {
  python -m venv backend\.venv
}
& backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt pyinstaller
Push-Location packaging
& ..\backend\.venv\Scripts\pyinstaller.exe --noconfirm pyinstaller.spec
Pop-Location

if (Test-Path "backend\dist") { Remove-Item -Recurse -Force "backend\dist" }
New-Item -ItemType Directory -Path "backend\dist" | Out-Null
Copy-Item -Recurse "packaging\dist\localdesk-backend" "backend\dist\localdesk-backend"

Write-Host "Electron uygulamasi derleniyor..."
npm install
npm --prefix frontend install
npm run dist:win

Write-Host "Kurulum dosyasi release klasorunde olusmalidir."
Write-Host "Ollama ve qwen3:4b installer icine gomulmez."
