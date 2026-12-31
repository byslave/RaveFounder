# LocalDesk AI v0.1

Türk muhasebe ofisi için yerel masaüstü asistan prototipi. Uygulama kendi penceresinde açılır, FastAPI backend'e bağlanır ve yanıtları Ollama üzerindeki `qwen3:4b` modelinden alır.

Bu klasör, depo kökündeki PULSE uygulamasından ve `neden-kaybettim` uygulamasından ayrıdır.

## Gizlilik

- OpenAI, Anthropic, Gemini veya Ollama cloud modeli kullanılmaz.
- PDF içeriği dış servise gönderilmez.
- Backend yalnızca `127.0.0.1` dinler.
- Yüklenen PDF metni çıkarıldıktan sonra silinir; belge parçaları yalnızca oturum belleğinde tutulur.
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

Windows:

```powershell
cd localdesk\backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\pytest
```

Taranmış PDF için Tesseract gerekir. Windows'ta Tesseract kurulumuna `tur` ve `eng` dil paketlerini ekleyin. `tesseract` PATH üzerinde olmalıdır. Anlamsal arama için:

```bash
ollama pull bge-m3
```

Ayrı bir terminalde Ollama:

```bash
set OLLAMA_NO_CLOUD=1
ollama serve
ollama pull qwen3:4b
```

Masaüstü uygulama:

```bash
cd localdesk
npm install
npm --prefix frontend install
```

Linux/macOS geliştirme kabuğu için backend sanal ortamı hazır olduktan sonra:

```bash
npm run build
LOCALDESK_DEV=0 npm start
```

Geliştirmede Vite ile çalıştırmak için üç süreç gerekir: backend, `npm --prefix frontend run dev`, ardından `LOCALDESK_DEV=1 npm run build:electron && electron .`

PDF eklemek için sohbet kutusundaki ataş simgesini kullanın veya dosyayı sohbet alanına bırakın. Sol panel başlıktaki ok ile kapanıp açılır. Belge yüklüyken "nasılsın" gibi genel sohbet belge sorusu sayılmaz.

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

## Test belgesi

`tests/ornek-belge.pdf` sentetik örnektir. Gerçek müşteri belgesi kullanmayın. On Türkçe soru `tests/questions.json` içindedir; ikisinin yanıtı belgede yoktur.
