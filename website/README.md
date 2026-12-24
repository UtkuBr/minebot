# Web sitesi

MineBot'u şifreli bir web sitesi olarak yayınlamak için gereken ek dosyalar.

Site iki parçadan oluşur ve kurmak için **deponun tamamı** gerekir:

| Ziyaretçinin gördüğü | Üreten dosya |
|---|---|
| Şifre ekranı | bu klasördeki `giris.py` |
| Logolu sohbet ekranı ve sol menü | ana klasördeki `app.py`, `src/` ve `odtu_emblem*.png` |

Sohbet ekranı hazır bir HTML dosyası değildir; `app.py` çalışırken üretilir. Yani sitede ve Windows programında aynı arayüz çalışır.

Bu klasördeki dosyalar:

| Dosya | Görev |
|---|---|
| `giris.py` | Giriş sayfası, şifre denetimi ve oturum kontrolü |
| `giris-ornek.html` | Giriş sayfasının tarayıcıya giden HTML'i; yalnızca görünümü incelemek içindir |
| `nginx.conf.ornek` | Giriş sayfasını ve sohbet ekranını tek adreste birleştiren nginx ayarı |

## Kurulum

1. Deponun tamamını sunucuya indirin ve ana klasördeki README'de anlatılan kaynak koddan kurulumu yapın. `.env` içinde `ALLOW_SOURCE_UPLOAD=false` ve `ALLOW_SETTINGS=false` yazın; aksi halde siteye giren herkes kaynak ekleyebilir ve modeli değiştirebilir.
2. Sohbet ekranını `/staj` yolunda başlatın:
   `streamlit run app.py --server.address=127.0.0.1 --server.port=8501 --server.baseUrlPath=staj`
3. Giriş şifresi oluşturun: `python3 website/giris.py ekle --ad bolum`
4. Giriş sayfasını başlatın: `python3 website/giris.py calistir`
5. `nginx.conf.ornek` dosyasını kendi alan adınıza ve sertifikanıza göre düzenleyip kullanın.

Doğru şifre girilince ziyaretçi `/staj/` adresine, yani sohbet ekranına yönlendirilir.
