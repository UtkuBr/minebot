# MineBot: Yaz Stajı Asistanı

Maden mühendisliği öğrencilerinin yaz stajı (summer practice) başvurusu, süreci ve raporu hakkındaki sorularını
bölüm belgelerine dayanarak yanıtlayan ve kaynağını (belge + sayfa) gösteren RAG tabanlı asistan.

## Nasıl çalışır

```
data/ içindeki PDF ve Excel dosyaları → parçalara bölme → bge-m3 → ChromaDB (vectordb/)
soru → konu tahmini → ChromaDB'de en ilgili parçalar → dil modeli → kaynaklı cevap
```

Dil modeli yalnızca bulunan parçalara dayanarak cevap verir. Bilgi belgelerde yoksa
"Bu bilgiye yüklenen belgelerde ulaşamadım." der.

## Çalıştırma

### Windows (MineBot.exe)
1. **Code → Download ZIP** ile indirin, zip dosyasına sağ tıklayıp **Tümünü ayıkla** deyin, çıkan klasördeki `MineBot.exe` dosyasını çalıştırın.
2. İlk açılışta Python, kütüphaneler ve arama modeli klasöre indirilir, belgeler indekslenir.
3. Açılan ekranda modeli seçin: Groq (ücretsiz API anahtarı), yerel model (Ollama) ya da Claude.

İlk açılışta masaüstüne bir MineBot kısayolu eklenir. Kısayol programı arkada başlatır ve sayfayı tarayıcıda açar.
`MineBot.exe` küçük bir başlatıcıdır; klasörün içinde kalmalıdır. Kaynağı `windows/MineBot.cs`,
derlemesi `windows/derle.ps1` (`-Kurulum` seçeneği bütün dosyaları içeren tek bir kurulum exe'si üretir).

**Kaldırma:** Windows'ta **Ayarlar → Uygulamalar → Yüklü uygulamalar** listesinden MineBot'u seçip **Kaldır** deyin ya da klasördeki
`MineBot_Kaldir.bat` dosyasını çalıştırın. Eklenen belgeler ve kayıtlı API anahtarı da silinir. Ollama kurulduysa ayrıca kaldırılır.

### Kaynak koddan (Python 3.12)
```bash
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # Linux/macOS: cp .env.example .env
python -m src.hazirla           # arama modelini indirir, belgeleri indeksler
streamlit run app.py            # http://localhost:8501
```

### Docker
```bash
cp .env.example .env
docker compose up --build       # http://localhost:8501
```

## Model seçimi

Model ve API anahtarı ilk açılışta ekrandan, sonra sol menüdeki Ayarlar bölümünden seçilir; anahtar
denendikten sonra `.env` dosyasına yazılır. Elle de girilebilir:

| `LLM_PROVIDER` | Gereken | Not |
|---|---|---|
| `ollama` | [Ollama](https://ollama.com/download) | Tamamen yerel. Model: `OLLAMA_CHAT_MODEL` |
| `groq` | `GROQ_API_KEY` | Ücretsiz anahtar, kullanım sınırı var |
| `anthropic` | `ANTHROPIC_API_KEY` | Ücretli |

Belge araması her durumda bilgisayarda, `bge-m3` ile yapılır; model `src/embeddings.py` içinde
değiştirilebilir (ardından `python -m src.ingest --reset`). Modeller arayüzde `app.py` içindeki `MODEL_PRESETS` ile listelenir.

## Kaynaklar

`data/` içinde yalnızca bölümün yaz stajı sayfasında herkese açık
olan belgeler vardır. Sıkça sorulan sorular dosyaları bölüme özel olduğu için depoda yoktur.

Kaynak eklemek için sol menüdeki **Kaynak ekle** bölümü kullanılabilir. Elle eklemek için dosya
`data/basvuru`, `data/staj_sureci` ya da `data/rapor` klasörüne konur; yeni dosyalar MineBot açılırken işlenir. Komutla:

```bash
python -m src.ingest            # ekle / güncelle
python -m src.ingest --reset    # dosya silindiyse ya da adı değiştiyse
```

Windows paketinde aynı işi `Belgeleri_Yeniden_Yukle.bat` yapar. Excel dosyalarında "Soru" ve "Cevap"
sütunları bulunmalıdır. Taranmış PDF'lerden metin okunamaz.

## Dosyalar

| Dosya | Görev |
|---|---|
| `app.py` | Arayüz (Streamlit): sohbet ekranı, sol menü, renkler |
| `odtu_emblem.png`, `odtu_emblem_white.png` | Arayüzdeki logolar |
| `src/ingest.py` | Belgeleri okur, böler, indeksler |
| `src/retriever.py`, `src/embeddings.py` | Belge araması |
| `src/phase_router.py` | Sorunun konusunu tahmin eder (başvuru, yaz stajı süreci, rapor) |
| `src/chatbot.py` | Talimat, bağlam ve cevap |
| `src/llm_client.py`, `src/ollama_client.py` | Ollama, Groq ve Claude bağlantısı |
| `src/ayarlar.py` | Ekrandan girilen model ve anahtarı doğrulayıp kaydeder |
| `src/hazirla.py` | Açılışta model ve indeks kontrolü |
| `src/tools.py` | Komut satırı araçları: kontrol listesi, rapor taslağı, tarih çıkarımı |
| `src/evaluate.py`, `src/tune_threshold.py`, `tests/` | Kalite ölçümü ve test soruları |
| `website/` | Şifreli web sitesi olarak yayınlamak için giriş sayfası ve nginx ayarı |

## Kalite ölçümü

```bash
python src/evaluate.py --mode retrieval --top-k 5
```
