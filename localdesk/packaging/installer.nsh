!macro customInstall
  DetailPrint "Ollama ve qwen3:4b kontrol ediliyor..."
  nsExec::ExecToStack 'cmd /C ollama --version'
  Pop $0
  ${If} $0 != 0
    MessageBox MB_OK|MB_ICONINFORMATION "Ollama bulunamadı.$\r$\n$\r$\nLocalDesk AI yerel model kullanır ve bulut AI servisine geçmez.$\r$\n$\r$\nKurulum:$\r$\n1. https://ollama.com/download adresinden Ollama'yı kurun.$\r$\n2. Komut satırında şu komutu çalıştırın:$\r$\nollama pull qwen3:4b"
  ${Else}
    nsExec::ExecToStack 'cmd /C ollama list'
    Pop $1
    Pop $2
    ${If} $2 == ""
      StrCpy $2 "model listesi alınamadı"
    ${EndIf}
    MessageBox MB_OK|MB_ICONINFORMATION "Ollama bulundu.$\r$\n$\r$\nKurulum modelleri kendisi indirmez.$\r$\nGerekirse şu komutları çalıştırın:$\r$\nollama pull qwen3:4b$\r$\nollama pull bge-m3$\r$\n$\r$\nTaranmış PDF için Tesseract OCR ve tur+eng dil paketleri gerekir.$\r$\nBulut model kullanılmaz."
  ${EndIf}
!macroend
