# LocalDesk AI v0.1

Türk muhasebe ofisi için yerel masaüstü asistan prototipi. Uygulama kendi penceresinde açılır, FastAPI backend'e bağlanır ve yanıtları Ollama üzerindeki `qwen3:4b` modelinden alır.

Bu klasör, depo kökündeki PULSE uygulamasından ve `neden-kaybettim` uygulamasından ayrıdır.

## Gizlilik

- OpenAI, Anthropic, Gemini veya Ollama cloud modeli kullanılmaz.
- PDF içeriği dış servise gönderilmez.
- Backend yalnızca `127.0.0.1` dinler.
- Yüklenen belgeler, çıkarılmış metin, parçalar, embedding ve sohbetler yerel uygulama veri klasöründe saklanır. Windows varsayılanı `%LOCALAPPDATA%\LocalDesk AI` dizinidir. `LOCALDESK_DATA_DIR` ile değiştirilebilir.
- Belge metni talimat olarak uygulanmaz.
- Sayfa referansları model çıktısından değil, retrieval metadata'sından gelir.

## Geliştirme

Python 3.11+, Node.js 22+, Ollama ve `qwen3:4b` gerekir.

```bash
cd localdesk/backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pytest
```

Windows 11 PowerShell:

```powershell
cd localdesk\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\pytest.exe
```

Taranmış PDF için Tesseract gerekir. UB Mannheim kurulumunda **Additional language data** altından Turkish (`tur`) seçin. English (`eng`) varsayılan gelir. Uygulama `tesseract` PATH'te yoksa `C:\Program Files\Tesseract-OCR\tesseract.exe` yolunu da arar. Gerekirse:

```powershell
$env:LOCALDESK_TESSERACT = "C:\Program Files\Tesseract-OCR\tesseract.exe"
```

Ollama modelleri:

```powershell
$env:OLLAMA_NO_CLOUD = "1"
ollama pull qwen3:4b
ollama pull bge-m3
ollama list
```

Masaüstü uygulama:

```powershell
cd localdesk
npm install
npm --prefix frontend install
npm start
```

Windows ön kontrol:

```powershell
cd localdesk
powershell -ExecutionPolicy Bypass -File packaging\windows-test.ps1
```

Linux/macOS geliştirme kabuğu için backend sanal ortamı hazır olduktan sonra:

```bash
cd localdesk/backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pytest
cd ..
npm install
npm --prefix frontend install
npm run build
LOCALDESK_DEV=0 npm start
```

Geliştirmede Vite ile çalıştırmak için üç süreç gerekir: backend, `npm --prefix frontend run dev`, ardından `LOCALDESK_DEV=1 npm run build:electron && electron .`

PDF, Word (.docx) veya Excel (.xlsx) eklemek için sohbet kutusundaki ataş simgesini kullanın veya dosyayı sohbet alanına bırakın. Sol panel başlıktaki ok ile kapanıp açılır. Belge yüklüyken "nasılsın" gibi genel sohbet belge sorusu sayılmaz. Uygulama yeniden açılınca belgeler ve sohbetler geri gelir.

## Merkezi sunucu ve istemci

Phase 5 ile Electron yalnızca istemcidir. Backend ayrı süreç olarak çalışır. İstemci Ollama'ya, veritabanına veya sunucu diskine doğrudan bağlanmaz.

Sunucu varsayılan olarak `127.0.0.1` dinler. Ofis ağı için `LOCALDESK_HOST` açıkça verilmelidir. Uzak istemci adresi HTTPS olmalıdır. Router port yönlendirme önerilmez.

İlk yönetici:

```powershell
$env:LOCALDESK_BOOTSTRAP_USER = "admin"
$env:LOCALDESK_BOOTSTRAP_PASSWORD = "degistirilecek-parola"
$env:LOCALDESK_DATA_DIR = "$env:LOCALAPPDATA\LocalDesk AI"
cd localdesk\backend
.\.venv\Scripts\python.exe run.py
```

İstemci:

```powershell
cd localdesk
$env:LOCALDESK_BACKEND_URL = "http://127.0.0.1:8765"
npm start
```

## Windows installer

PyInstaller Windows ikilisini yalnızca Windows üzerinde üretir. Kurulum dosyası Windows 11 x64 makinede üretilmelidir:

```powershell
cd localdesk
powershell -ExecutionPolicy Bypass -File packaging\build-windows.ps1
```

Beklenen çıktı: `localdesk/release/LocalDesk-AI-Setup-0.1.0.exe`

Installer Ollama'yı ve `qwen3:4b` modelini içermez. Ollama yoksa kurulum yönergesi gösterir. Model yoksa `ollama pull qwen3:4b` komutunu hatırlatır. Bulut modele geçmez.

Bu prototip temiz bir Windows ortamında kurulup açılmadan taşınabilir veya üretime hazır sayılmaz.

## Belge zekâsı

- PDF metni sayfa sayfa çıkarılır. Boş sayfalar `empty_pages` olarak bildirilir, sessizce yok sayılmaz.
- Metin katmanı zayıf veya yoksa sayfa yerelde Tesseract OCR ile okunur. Dil: `tur+eng`. OCR yoksa uygulama bunu açıkça söyler. Bulut OCR kullanılmaz.
- Parçalar belge kimliği, dosya adı ve sayfa numarası taşır. Cümleler gereksiz yere bölünmez.
- Arama hibrittir: BM25 + eş anlamlılar + `bge-m3` anlamsal benzerlik. `LOCALDESK_EMBED_MODEL` varsayılanı `bge-m3`'tür. Model yoksa yalnızca yerel anahtar kelime araması çalışır; dış embedding API kullanılmaz.
- `bge-m3` kurulumu: `ollama pull bge-m3`. Model yaklaşık 1.2 GB'dır ve `qwen3:4b` ile birlikte 8 GB VRAM'e sığacak şekilde ayrı yüklenir.
- Birden fazla PDF aynı anda tutulur. Çelişen oranlar ayrı kaynaklarla bildirilir.
- Kaynak satırı modelden değil, retrieval metadata'sından eklenir.
- Model adı `LOCALDESK_MODEL` ile değiştirilebilir. Varsayılan `qwen3:4b`. Bulut modele geçilmez.

## Windows sorun giderme

Tesseract yoksa durum satırında `OCR yok` görünür. Taranmış PDF yüklenince uygulama Tesseract kurulumunu ister. PowerShell'de:

```powershell
tesseract --version
& "C:\Program Files\Tesseract-OCR\tesseract.exe" --list-langs
```

`tur` veya `eng` yoksa `tur.traineddata` ve `eng.traineddata` dosyalarını `C:\Program Files\Tesseract-OCR\tessdata` klasörüne koyun. Eksik Türkçe paket varken uygulama OCR'yi İngilizceye sessizce düşürmez.

Ollama kapalıysa uygulama `Ollama çalışmıyor` der. Model yoksa:

```powershell
ollama serve
ollama pull qwen3:4b
ollama pull bge-m3
ollama list
```

`bge-m3` yoksa sohbet ve anahtar kelime araması çalışır, anlamsal arama kapanır. Embedding isteği başarısız olursa uygulama dış servise geçmez; aynı yerel anahtar kelime aramasına döner. Kontrol:

```powershell
Invoke-RestMethod http://127.0.0.1:11434/api/embed -Method Post -ContentType "application/json" -Body '{"model":"bge-m3","input":"KDV oranı"}'
```

## Test belgesi

`tests/ornek-belge.pdf` sentetik örnektir. Gerçek müşteri belgesi kullanmayın. On Türkçe soru `tests/questions.json` içindedir; ikisinin yanıtı belgede yoktur.
