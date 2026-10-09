# MineBot — ODTÜ Maden Mühendisliği Staj Asistanı

ODTÜ Maden Mühendisliği öğrencilerinin staj **başvurusu**, **staj süreci** ve **staj raporu**
sorularını bölüm belgelerine dayanarak yanıtlayan, cevabının kaynağını (dosya + sayfa) gösteren
RAG (Retrieval-Augmented Generation) tabanlı yapay zeka asistanı.

Geliştiren: **Utku Bakır** (ODTÜ Maden Mühendisliği, öğrenci asistanı) · Nisan – Ekim 2026

---

## Nasıl çalışır?

```
data/{basvuru,staj_sureci,rapor}/*.pdf|*.xlsx
        │  src/ingest.py  (metin çıkarma → cümle bazlı chunk → embedding)
        ▼
   vectordb/  (ChromaDB)
        ▲
soru ─► src/phase_router.py ─► src/retriever.py ─► src/chatbot.py ─► app.py (Streamlit)
        (faz tespiti)          (en ilgili parçalar)   (LLM cevabı)      (arayüz + kaynaklar)
```

1. Belgeler ~350 token'lık, %20 örtüşmeli, cümle sınırına duyarlı parçalara bölünür; her parçaya
   `[Kaynak | Sayfa | Faz]` başlığı eklenir.
2. Parçalar embedding modeliyle vektöre çevrilip ChromaDB'ye yazılır.
3. Soru gelince faz (başvuru / staj süreci / rapor) anahtar kelimelerle tahmin edilir, en yakın
   parçalar getirilir. "Rapor formatı nasıl olmalı?" gibi kapsamlı sorularda kaynak sayısı otomatik artar.
4. LLM yalnızca bu parçalara dayanarak cevap verir; bilgi yoksa
   *"Bu bilgiye yüklenen belgelerde ulaşamadım."* der. Kaynaklar cevabın altında listelenir.

## Sağlayıcılar (`.env` ile seçilir)

| Katman | Seçenek | Ayar | Not |
|---|---|---|---|
| LLM | **Groq** (varsayılan) | `LLM_PROVIDER=groq`, `GROQ_API_KEY` | Ücretsiz katman; Llama 3.3 70B, GPT-OSS 120B, Llama 3.1 8B |
| LLM | Claude (Anthropic) | `LLM_PROVIDER=anthropic`, `ANTHROPIC_API_KEY` | Ücretli, en yüksek kalite |
| LLM | Ollama (tam yerel) | `LLM_PROVIDER=ollama`, `OLLAMA_CHAT_MODEL` | GPU'lu bilgisayar gerekir, veri dışarı çıkmaz |
| Embedding | **Yerel** (varsayılan) | `EMBED_PROVIDER=local` | `intfloat/multilingual-e5-large`, anahtar gerekmez |
| Embedding | Voyage AI | `EMBED_PROVIDER=voyage`, `VOYAGE_API_KEY` | API üzerinden |

> Embedding sağlayıcısı veya modeli değişirse veritabanı yeniden oluşturulmalıdır:
> `python -m src.ingest --reset`

## Kurulum

### Windows — hazır paket
Teslim paketindeki `MineBot` klasöründe taşınabilir Python ve hazır veritabanı bulunur.
`.env` dosyasına Groq anahtarını yazıp `MineBot.exe`'ye çift tıklamak yeterlidir.

### Kaynak koddan
```bash
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # Linux/macOS: cp .env.example .env  → GROQ_API_KEY'i doldur
python -m src.ingest --reset    # vektör veritabanını oluştur (ilk seferde model indirilir)
streamlit run app.py            # http://localhost:8501
```

### Docker
```bash
docker compose up --build -d
```

### Linux sunucu (systemd + nginx)
`/etc/systemd/system/staj-chatbot.service`:
```ini
[Service]
User=utku
WorkingDirectory=/opt/minebot
ExecStart=/usr/bin/python3 -m streamlit run app.py --server.address=127.0.0.1 --server.port=8501 --server.headless=true
Restart=on-failure
```
nginx `proxy_pass http://127.0.0.1:8501;` ile WebSocket başlıklarını (`Upgrade`, `Connection`) iletmelidir.

## Komutlar

```bash
python -m src.ingest                       # tüm belgeleri ekle/güncelle
python -m src.ingest --phase rapor         # tek faz
python -m src.ingest --reset               # sıfırdan oluştur
python -m src.chatbot --query "Staj başvurusu için hangi belgeler gerekli?"
python -m src.retriever --query "rapor formatı" --phase rapor --top-k 5
python src/evaluate.py --mode retrieval --top-k 5   # MRR, Recall@K, NDCG@K
python src/tune_threshold.py                        # cosine eşiği kalibrasyonu
```

## Belgeler (data/ klasörü)
Bilgi tabanını oluşturan bölüm belgeleri gizli tutulduğu için **bu repoda yer almaz**.
Çalıştırmak için belgeleri şu yapıda `data/` klasörüne koyup `python -m src.ingest --reset` çalıştırın:

```
data/basvuru/      başvuru yönergeleri, başvuru SSS (Excel)
data/staj_sureci/  staj rehberi, staj süreci SSS (Excel)
data/rapor/        rapor şablonları, APA/intihal belgeleri, rapor SSS (Excel)
```

## Yeni belge ekleme
PDF veya soru-cevap Excel'ini ilgili klasöre koy (`data/basvuru`, `data/staj_sureci`, `data/rapor`)
ve `python -m src.ingest` çalıştır. Dosya silindi veya adı değiştiyse `--reset` kullan.

## Dosya yapısı

| Dosya | Görev |
|---|---|
| `app.py` | Streamlit arayüzü: çoklu sohbet, TR/EN dil, model profili, kaynak kartları, şifre ekranı |
| `src/ingest.py` | PDF/Excel → chunk → embedding → ChromaDB |
| `src/retriever.py` | Sorgu embedding'i + ChromaDB araması + eşik filtresi |
| `src/chatbot.py` | Sistem promptu, bağlam oluşturma, kapsamlı soru algılama, akışlı cevap |
| `src/llm_client.py` | Groq / Anthropic / Ollama ortak arayüzü |
| `src/embeddings.py` | Yerel (fastembed) / Voyage embedding ortak arayüzü |
| `src/phase_router.py` | Sorudan faz tahmini |
| `src/tools.py` | Kontrol listesi, rapor taslağı, son tarih çıkarımı araçları |
| `src/evaluate.py`, `src/tune_threshold.py` | Retrieval ve uçtan uca değerlendirme |
| `tests/*.csv` | 40 soruluk test seti, 21 soruluk retrieval seti |

## Güvenlik
- API anahtarları yalnızca `.env` dosyasında tutulur; `.env` git'e eklenmez.
- `APP_PASSWORD` doluysa arayüz şifre ekranıyla açılır.
