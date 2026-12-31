$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

function Test-Command($Name) {
  return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

Write-Host "LocalDesk AI Windows 11 on kontrol"
Write-Host "Klasor: $(Get-Location)"

if (-not (Test-Command python)) { throw "Python bulunamadi. Python 3.11+ kurun ve PATH'e ekleyin." }
if (-not (Test-Command npm)) { throw "Node.js / npm bulunamadi. Node.js 22+ kurun." }
if (-not (Test-Command ollama)) { throw "Ollama bulunamadi. https://ollama.com/download adresinden kurun." }

$tesseract = $null
if (Test-Command tesseract) {
  $tesseract = (Get-Command tesseract).Source
} elseif (Test-Path "C:\Program Files\Tesseract-OCR\tesseract.exe") {
  $tesseract = "C:\Program Files\Tesseract-OCR\tesseract.exe"
} elseif ($env:LOCALDESK_TESSERACT -and (Test-Path $env:LOCALDESK_TESSERACT)) {
  $tesseract = $env:LOCALDESK_TESSERACT
}

if (-not $tesseract) {
  Write-Host "Tesseract bulunamadi. Taranmis PDF OCR calismaz."
  Write-Host "Kurulum: https://github.com/UB-Mannheim/tesseract/wiki"
} else {
  Write-Host "Tesseract: $tesseract"
  $langs = & $tesseract --list-langs
  Write-Host ($langs -join "`n")
  if ($langs -notcontains "tur") { Write-Host "EKSIK: tur dil paketi" }
  if ($langs -notcontains "eng") { Write-Host "EKSIK: eng dil paketi" }
}

Write-Host "Ollama modelleri:"
ollama list
$models = ollama list | Out-String
if ($models -notmatch "qwen3:4b") { Write-Host "EKSIK: ollama pull qwen3:4b" }
if ($models -notmatch "bge-m3") { Write-Host "EKSIK: ollama pull bge-m3" }

Write-Host "On kontrol bitti. Uygulamayi baslatmak icin:"
Write-Host "  cd localdesk"
Write-Host "  npm start"
