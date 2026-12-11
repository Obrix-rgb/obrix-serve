# obrix-serve

**Python / PHP / Node.js / statik siteleri tek komutla yerel ağda başlatır ve isteğe bağlı olarak
Tor ağında bir `.onion` adresinden yayınlar.**

Klasörü gösterirsin, türünü kendi anlar (Django, Flask, FastAPI, WSGI, PHP, Node, statik…),
8000–8999 arasından boş bir port bulur, arka planda başlatır ve hem `http://192.168.x.x:PORT`
hem de (istersen) `http://xxxxxxxx…onion` adresini verir. Veritabanı, hesap, panel sunucusu yok;
her şey tek makinede, dosya tabanlı.

```
$ obrix ekle ~/projeler/blog --tor
eklendi: blog
  yol   : /home/ali/projeler/blog
  tür   : Django
  komut : /home/ali/projeler/blog/.venv/bin/python manage.py runserver --noreload --insecure 0.0.0.0:8000
  • Django projesi: manage.py runserver (--noreload)

$ obrix baslat blog
blog: hazır  http://127.0.0.1:8000
       yerel ağ: http://192.168.1.42:8000
       onion    : http://k3j7…x2ad.onion
```

---

## İçindekiler

- [Ne yapar](#ne-yapar)
- [Kurulum](#kurulum)
- [Hızlı başlangıç](#hızlı-başlangıç)
- [Komutlar](#komutlar)
- [Otomatik tür tespiti](#otomatik-tür-tespiti)
- [Tor / .onion](#tor--onion)
- [Tarayıcı panosu](#tarayıcı-panosu)
- [Elle komut ve yer tutucular](#elle-komut-ve-yer-tutucular)
- [Dosyalar nerede](#dosyalar-nerede)
- [Nasıl çalışır](#nasıl-çalışır)
- [Testler](#testler)
- [Güvenlik](#güvenlik)
- [Sınırlar](#sınırlar)
- [Lisans](#lisans)

---

## Ne yapar

| Özellik | Ayrıntı |
|---|---|
| **Tür otomatik tespiti** | Django (`manage.py`), Flask, FastAPI/Starlette, herhangi bir WSGI/ASGI uygulaması, uygulama fabrikası (`create_app`), PHP (`php -S`), Node (`npm run start/dev`), statik klasör |
| **Yerel ağ yayını** | Varsayılan olarak `0.0.0.0`: telefondan, tabletten, TV'den aynı Wi-Fi'daki herkes açar. `--yalniz-yerel` ile yalnız `127.0.0.1` |
| **İsteğe bağlı Tor** | Site başına `.onion` açılır/kapanır. Tor süreci obrix-serve tarafından yönetilir (kurulu `tor` ikilisi kullanılır, kendi veri dizini ve `torrc`'si vardır) |
| **Kalıcı süreçler** | `baslat` sonrası terminal kapanabilir; siteler ayakta kalır. `durdur`, `sil`, `log -f` |
| **Kayıt defteri** | Siteler `~/.config/obrix-serve/sites.json`'da; süreçler `pids/`, loglar `logs/` altında |
| **Sağlık kontrolü** | Başlatma sonrası port gerçekten dinliyor mu diye bekler; süreç hemen öldüyse logun sonunu gösterir |
| **Panorama (panel)** | `obrix panel` → tarayıcıda kartlar, başlat/durdur/onion düğmeleri; `--lan` ile ağa açılırken jeton ister |
| **Bağımlılıksız** | Yalnızca Python standart kütüphanesi. `pip install` edilecek paket yok (tor/php/node isteğe bağlı) |

---

## Kurulum

Gereken: **Python 3.9+**. İsteğe bağlı: `php-cli` (PHP siteleri), `node`+`npm` (Node siteleri),
`tor` (`.onion` yayını).

```bash
git clone https://github.com/Obrix-rgb/obrix-serve.git
cd obrix-serve

# 1) kurulumsuz kullanım (her yerden erişmek için alias)
python3 -m obrixserve --surum
alias obrix="PYTHONPATH=$PWD python3 -m obrixserve"

# 2) ya da kur (izole komut satırı aracı)
pipx install .
#    veya
python3 -m pip install --user .
```

`tor` / `php` eksikse:

```bash
sudo apt install tor php-cli          # Debian/Ubuntu
pkg install tor php                   # Termux
brew install tor php                  # macOS
```

---

## Hızlı başlangıç

```bash
obrix ekle ~/siteler/kisisel --ad kisisel        # türü kendi bulur
obrix baslat kisisel                             # yerel ağda aç
obrix liste                                      # tablo: durum, port, onion
obrix log kisisel -f                             # canlı log
obrix durdur kisisel

obrix ekle ~/siteler/gizli --tor                 # .onion ile ekle
obrix baslat gizli                               # tor gerekirse kendiliğinden başlar
```

Birden fazla site aynı anda:

```bash
obrix baslat --hepsi
obrix durdur --hepsi
```

---

## Komutlar

| Komut | İşi |
|---|---|
| `obrix ekle <yol> [--ad] [--tur] [--komut] [--tor] [--yalniz-yerel] [--belge] [--ortam K=V]` | Site kaydet |
| `obrix liste [--json]` | Tablo / JSON |
| `obrix baslat [ad...] [--hepsi]` | Başlat (onion açıksa tor'u da kaldırır) |
| `obrix durdur [ad...] [--hepsi]` | Süreç grubunu kapat (SIGTERM → SIGKILL) |
| `obrix yeniden <ad>` | Durdur + başlat |
| `obrix durum [ad] [--json]` | Ayrıntı: pid, komut, süre, adresler, notlar |
| `obrix log <ad> [-n 40] [-f]` | Log göster / takip et |
| `obrix tani <yol>` | Sunucu açmadan "bu klasör ne?" raporu |
| `obrix sil <ad>` | Kayıttan çıkar (dosyalara dokunmaz) |
| `obrix tor ac\|kapat\|durum\|baslat\|durdur [ad] [--json]` | Tor yönetimi |
| `obrix panel [--port 8383] [--lan] [--kapat]` | Tarayıcı panosu |

Türler: `auto` (varsayılan), `python`, `django`, `php`, `node`, `static`.

---

## Otomatik tür tespiti

Sıra: **Python → PHP → Node → statik**. Zorlamak için `--tur` kullanın.

| Bulgu | Yorum | Çalıştırılan |
|---|---|---|
| `manage.py` | Django | `python manage.py runserver --noreload --insecure 0.0.0.0:PORT` |
| `app.py`, `main.py`, `wsgi.py`, `asgi.py`, `server.py`, `run.py`, `index.py`, `site.py`, `api.py` (kök ya da `app/ src/ backend/ server/ api/ core/`) | Python | Dahili çalıştırıcı: nesneyi bulur, türüne göre servis eder |
| `requirements.txt`, `pyproject.toml`, `setup.py`, `Pipfile`, `*.py` | Python | aynı |
| `index.php`, `composer.json`, `*.php` | PHP | `php -S 0.0.0.0:PORT -t <docroot>` |
| `package.json` (`start`/`dev`/`serve`/`preview` betiği) | Node | `npm run <betik>` + `PORT`/`HOST` ortam değişkenleri |
| `index.html`, `dist/`, `public/`, `build/`… | Statik | Dahili çok iş parçacıklı dosya sunucusu (dizin listeli) |

Python çalıştırıcısının kararı:

| Nesne | Nasıl servis edilir |
|---|---|
| `Flask` | `app.run(threaded=True, use_reloader=False)` |
| `FastAPI` / `Starlette` / ASGI | `uvicorn.run(app, …)` (uvicorn sitenin ortamında olmalı) |
| WSGI uygulaması (`application(environ, start_response)`) | `werkzeug.serving.run_simple` varsa, yoksa `wsgiref` (iş parçacıklı) |
| `create_app()` / `make_app()` fabrikası | Çağrılır, sonucun türüne göre |
| Hiçbiri | Uyarı verip statik sunucuya düşer |

Sanal ortam otomatik kullanılır: `.venv/bin/python`, `venv/bin/python`, `env/bin/python`
(Windows karşılıkları da) — yani sitenin bağımlılıkları kendi ortamından gelir.

PHP'de `public/ www/ htdocs/ web/ html/` klasörü varsa belge kökü orası olur; `composer.json`
varsa (ya da belge kökü alt klasörse) tüm istekler `index.php` üzerinden geçirilir (front
controller kalıbı). `router.php` varsa o kullanılır.

---

## Tor / .onion

```bash
obrix tor ac blog        # blog için gizli servis aç (gerekirse tor'u başlatır)
obrix tor durum          # tor durumu + site başına onion adresi
obrix tor durum --json
obrix tor kapat blog
obrix tor baslat|durdur
```

Nasıl çalışır:

- **Tek bir tor süreci** obrix-serve tarafından yönetilir. Kendi `DataDirectory`'si
  (`~/.config/obrix-serve/tor/data`) ve üretilen `torrc`'si (`…/tor/torrc`) vardır; sistemin
  `/etc/tor/torrc` dosyasına **dokunulmaz**.
- `SocksPort 0`, `ControlPort 0` → tor yalnız gizli servis barındırır, yerel bir SOCKS vekili
  açmaz (istemek isteyen torrc'yi elle düzenleyebilir).
- Onion'i açık her site için `HiddenServiceDir …/tor/hs/<ad>` + `HiddenServicePort 80 127.0.0.1:<port>`.
- Site eklenince/çıkarılınca ya da port değişince `torrc` yeniden yazılır ve tor'a **SIGHUP**
  gönderilir; tor servis listesini çalışırken tazeler.
- Adres dosyası: `~/.config/obrix-serve/tor/hs/<ad>/hostname` (v3, 56 karakter).
  **Bu klasörü yedeklerseniz onion adresiniz kalıcı olur**; silerseniz yeni adres üretilir.
- İlk bootstrap ~10–40 sn sürer; `obrix baslat` bu sırada bekler ve `%100` olunca adresi yazar.

> ⚠️ Tor üzerinden yayın **herkese açık** demektir: adresi bilen (ya da dizin listesinde gören)
> herkes sitenizi açar. Varsayılan olarak kimlik doğrulama yoktur. Kişisel veri, yönetim paneli
> veya zayıf parolalı arayüzleri onion'a açmayın; gerekiyorsa uygulamanın kendi girişini kullanın.

---

## Tarayıcı panosu

```bash
obrix panel               # http://127.0.0.1:8383
obrix panel --lan         # ağa aç (jeton zorunlu, ekranda yazar)
obrix panel --kapat
```

Kart görünümü: site adı, türü, yolu, adresler (yerel / ağ / onion), notlar; **Başlat / Durdur /
Yeniden / Onion** düğmeleri. 4 saniyede bir kendini tazeler. `--lan` ile açıldığında
`/api/*` uçları `X-Token` (veya `?t=`) ister; jetsiz istek 403 alır.

---

## Elle komut ve yer tutucular

Tanınmayan bir çatı (Rails, Go, .NET, özel betik…) için kendi komutunuzu verin:

```bash
obrix ekle ~/proje --ad proje --komut "bundle exec rails server -b {host} -p {port}"
obrix ekle ~/oyun   --ad oyun  --komut "python3 -m http.server {port} --bind {host} --directory {path}"
```

Yer tutucular: `{host}` `{port}` `{path}` `{docroot}` `{python}` `{node}` `{php}`.
Ortam değişkenleri: `--ortam ANAHTAR=değer` (birden çok kez), artı otomatik `PORT`, `HOST`,
`OBRIX_SERVE_SITE`, `PYTHONUNBUFFERED=1`.

---

## Dosyalar nerede

| Yol | İçerik |
|---|---|
| `~/.config/obrix-serve/sites.json` | Site kayıtları (ad, yol, tür, port, onion, notlar) |
| `~/.config/obrix-serve/logs/<ad>.log` | Site çıktısı (8 MB'da bir `.log.1`'e döner) |
| `~/.config/obrix-serve/pids/<ad>.json` | PID + çalıştırılan komut + başlangıç zamanı |
| `~/.config/obrix-serve/tor/` | `torrc`, `data/`, `hs/<ad>/`, `tor.log` |

`OBRIX_SERVE_HOME=/başka/yer` ile tümünü taşıyabilirsiniz (testler bunu kullanır).
Site kaydı silinince log ve pid dosyası da silinir; **proje dosyalarınıza asla dokunulmaz**.

---

## Nasıl çalışır

| Dosya | Satır | İşi |
|---|---|---|
| `obrixserve/cli.py` | ~470 | argparse komutları, tablo çıktısı, tor açma akışı |
| `obrixserve/site.py` | ~380 | `Site` modeli, plan→komut doldurma, kopuk süreç başlatma/durdurma, PID doğrulama, kayıt defteri |
| `obrixserve/detect.py` | ~290 | Tür tespiti ve `Plan` (komut şablonu + notlar/uyarılar) |
| `obrixserve/runner.py` | ~250 | Sitenin python'u ile çalışan **bağımsız** çalıştırıcı (Flask/ASGI/WSGI/statik) |
| `obrixserve/tor.py` | ~230 | torrc üretimi, tor süreci, SIGHUP, onion adresi, `--verify-config` |
| `obrixserve/panel.py` | ~330 | Panonun HTTP sunucusu ve tek sayfa arayüzü |
| `obrixserve/util.py` | ~280 | port/IP/log/JSON/süreç yardımcıları, renkler |

Süreçler `start_new_session=True` ile başlatılır: terminal kapansa da yaşarlar. PID'ler
`/proc/<pid>/environ` içindeki `OBRIX_SERVE_SITE=<ad>` işaretiyle doğrulanır — böylece
PID yeniden kullanılsa bile yanlış süreç öldürülmez.

---

## Testler

```bash
python3 -m unittest discover -s tests -t . -v      # 57 test (ağ gerekmez)
OBRIX_TEST_TOR=1 python3 -m unittest tests.test_tor -v   # gerçek tor + onion (ağ gerekir)
```

Kapsam: tür tespiti (statik/PHP/Python/Django/Node/venv/zorlama), çalıştırıcı (statik, WSGI,
`--probe`), yönetici (ekle/kaydet/başlat/durdur/sil, port çakışması, log, elle komut, `127.0.0.1`
kilidi), komut satırı (uçtan uca `ekle → baslat → durum → durdur`), yardımcılar, torrc üretimi.

Bu depodaki sürümde ayrıca elle doğrulanan senaryolar: **Django 6.1**, **Flask 3.1**,
**FastAPI + uvicorn**, **PHP 8.4**, **Node 22** ve **statik** sitelerin gerçekten servis ettiği;
ve `.onion` adresinin bir Tor istemcisi (SOCKS5) üzerinden sayfayı döndürdüğü.

---

## Güvenlik

- Yerel ağ yayını **varsayılan**dır (telefondan açabilmek için). İstemiyorsanız
  `--yalniz-yerel` ile ekleyin ya da `sites.json`'da `"lan": false` yapın.
- Bu araç geliştirme sunucularını çalıştırır; **üretim sunucusu değildir** (HTTPS yok,
  kimlik doğrulama yok, süreç gözetimi yok).
- `tor ac` o siteyi internete açar. Adresi paylaşmadan önce uygulamanın kendi girişini,
  yönetim panellerini ve `DEBUG` ayarlarını gözden geçirin.
- Tor gizli servisi **yalnızca** `127.0.0.1:<port>`'a bağlanır; LAN adresine değil.
- Pano varsayılan olarak yalnız `127.0.0.1`'de dinler. `--lan` kullanırsanız jeton zorunludur,
  yine de pano bir "uzaktan kumanda"dır: güvenilmeyen ağlara açmayın.

---

## Sınırlar

- **Süreç gözetimi yok**: site çökerse kendiliğinden yeniden başlamaz (`obrix baslat` ile
  yeniden başlatın). systemd/supervisor entegrasyonu bilerek dışarıda bırakıldı.
- **Tek tor süreci**: tüm onion servisleri aynı tor'u paylaşır; tor çökerse hepsi durur
  (`obrix tor baslat`).
- **Django statik dosyaları** `--insecure` ile servis edilir (geliştirme kolaylığı);
  üretimde `collectstatic` + gerçek sunucu gerekir.
- **ASGI** için `uvicorn` sitenin ortamında kurulu olmalı; yoksa çalıştırıcı açık hata verir.
- **PHP yerleşik sunucusu** tek süreçlidir; eşzamanlı yük altında yavaşlar.
- Port aralığı 8000–8999; doluysa rastgele boş port seçilir (ve kayda yazılır).
- Windows/macOS'ta çalışır ama `127.0.0.1` dışına yayın ve PID doğrulaması Linux'ta test edildi.

---

## Lisans

MIT — [LICENSE](LICENSE). Tor, PHP, Node.js ve çatıların kendi lisansları geçerlidir.
