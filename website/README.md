# Web sitesi

MineBot'u şifreli bir web sitesi olarak yayınlamak için gereken dosyalar.

| Dosya | Görev |
|---|---|
| `giris.py` | Giriş sayfası ve oturum kontrolü |
| `nginx.conf.ornek` | Giriş sayfasını ve MineBot'u tek adreste birleştiren nginx ayarı |

1. Ana klasördeki kurulumu yapın. `.env` içinde `ALLOW_SOURCE_UPLOAD=false` ve `ALLOW_SETTINGS=false` yazın; aksi halde siteye giren herkes kaynak ekleyebilir ve modeli değiştirebilir.
2. MineBot'u `/staj` yolunda başlatın:
   `streamlit run app.py --server.address=127.0.0.1 --server.port=8501 --server.baseUrlPath=staj`
3. Giriş şifresi oluşturun: `python3 website/giris.py ekle --ad bolum`
4. Giriş sayfasını başlatın: `python3 website/giris.py calistir`
5. `nginx.conf.ornek` dosyasını kendi alan adınıza ve sertifikanıza göre düzenleyip kullanın.

Giriş yapıldıktan sonra açılan ekran ana klasördeki `app.py` dosyasıdır.
