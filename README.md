<p align="center">
  <a href="https://cllxswq.github.io/SmartRoom-Hub/hub/static/?demo"><img src="docs/oda.gif" width="640" alt="İzometrik oda: gün batar, hareket algılanınca lamba yanar, odak modu başlar, fan döner ve ışık renk değiştirir"></a>
</p>

<h1 align="center">SmartRoom-Hub</h1>

<p align="center">
  Raspberry Pi ve ESP32 ile çalışan akıllı oda. Panelde gördüğün oda, gerçek odanın canlı hâli.
</p>

<p align="center">
  <b><a href="https://cllxswq.github.io/SmartRoom-Hub/hub/static/?demo">Canlı demoyu dene</a></b> ·
  <a href="#kartsız-dene">Kartsız dene</a> ·
  <a href="#kurulum">Kurulum</a> ·
  <a href="#sınırlar">Sınırlar</a>
</p>

Işığı açınca çizimdeki lamba yanar, fan hızlanınca pervane hızlanır, hava kararınca pencerede yıldızlar çıkar. Lambaya ve fana çizimin üstünden de basabilirsin.

Bulut yok, hesap yok. Her şey ev ağında kalır.

> **Durum: aktif geliştiriliyor.** Hub, panel ve MQTT haberleşmesi sahte bir ESP32 ile uçtan uca denendi, ESP32 kodu derleniyor. Gerçek kartlarla ve Raspberry Pi üzerinde deneme sırada.

![Web paneli, simülasyon verisiyle](docs/panel.png)

## Neler yapar?

| Özellik | Nasıl çalışır? |
|---|---|
| **Akıllı fan** | 27 °C'de açılır, ısındıkça hızlanır, 25,5 °C'nin altında kapanır |
| **Hareketle ışık** | Oda karanlıksa ve hareket varsa yanar, 5 dakika hareketsizlikte söner |
| **Gece kısması** | 23.00-07.00 arasında otomatik ışık loş ve sıcak yanar |
| **Odak modu** | Süre boyunca odak ışığı yanar, bitince 10 saniye yeşil nefes alır ve eski ışığa döner |
| **Sahneler** | Çalışma, Film, Gün batımı, Parti, Gece, Hepsi kapalı |
| **Geçmiş** | Sıcaklık ve nem 30 gün saklanır, panelde 1 saat, 24 saat ve 7 günlük grafik |

**Son söz sende.** Işığa ya da fana elle dokunursan otomasyon o cihaz için 15 dakika bekler.
**Pi kapansa da çalışır.** Işık ve fan butonları doğrudan ESP32'ye bağlıdır.

## Sistem

![ESP32 ölçümleri MQTT ile Raspberry Pi'ye gönderir, tarayıcı paneli canlı izler](docs/sistem.svg)

| MQTT konusu | Yön | Örnek |
|---|---|---|
| `smartroom/room1/telemetry` | ESP32 → Pi | `{"temp":24.6,"hum":45,"lux":62,"motion":true,"rssi":-56,"uptime":840}` |
| `smartroom/room1/state` | ESP32 → Pi | `{"light":{"on":true,"color":"#ff6a2b","brightness":60,"effect":"breathe"},"fan":40}` |
| `smartroom/room1/set` | Pi → ESP32 | `{"fan":70}` |
| `smartroom/room1/button` | ESP32 → Pi | `{"n":3}` |
| `smartroom/room1/status` | ESP32 → Pi | `online`, bağlantı koparsa broker `offline` yayınlar |

## Kartsız dene

```
cd hub
python3 main.py --sim
```

Windows'ta `py main.py --sim`. Sonra <http://localhost:8080> adresini aç. Ek paket gerekmez. Simülasyonda bir gün 4 dakika sürer, gece olmasını bekle.

## Devre

![ESP32 bağlantı şeması](docs/devre.svg)

| Pin | Parça |
|---|---|
| 13, 14, 27 | Işık, fan ve odak butonu > GND |
| 25, 26, 33 | Ortak katot RGB LED'in R, G, B bacakları (her birine 220 Ω) |
| 32 | IRLZ44N MOSFET kapısı (220 Ω seri, 10 kΩ GND'ye) > 5V fan |
| 4 | DHT22 modülü |
| 23 | PIR (HC-SR501) |
| 34 | LDR ve 10 kΩ gerilim bölücü |

- Fanı ESP32 pininden ya da 3V3'ten besleme. Ayrı 5V kaynak kullan ve GND'leri birleştir.
- 1N5819 diyotun çizgili ucu 5V tarafına bakar.
- Bütün parçalar şart değil. Olmayan sensörü `room_node.ino` başında `0` yap.
- Ortak anotlu LED için `COMMON_ANODE 1` yap, uzun bacağı GND yerine 3V3'e bağla.

## Kurulum

### 1. Raspberry Pi

```
git clone https://github.com/cllxswq/SmartRoom-Hub.git
cd SmartRoom-Hub
bash deploy/install.sh
```

Betik Mosquitto'yu şifreli kurar, hub'ı açılışta başlayan bir servis yapar ve sonunda panel adresiyle ESP32'ye yazacağın MQTT bilgilerini gösterir.

> Mosquitto zaten kuruluysa dikkat: betik 1883 portu için şifresiz erişimi kapatan bir ayar ekler ve Mosquitto'yu yeniden başlatır. Şifresiz bağlanan eski cihazların bağlanamaz; kendi 1883 ayarın varsa önce onunla birleştir.

### 2. ESP32

1. Arduino IDE'de **esp32** (Espressif, 3.x) kart paketini kur.
2. Kütüphane yöneticisinden **PubSubClient**, **ArduinoJson** (7.x) ve **DHT sensor library** (Adafruit) kur.
3. `firmware/room_node/secrets.example.h` dosyasını aynı klasöre `secrets.h` adıyla kopyala ve doldur.
4. Kart olarak **ESP32 Dev Module** seç ve `room_node.ino` dosyasını yükle.

`secrets.h` ve `config.json` git'e eklenmez, şifrelerin repoya gitmez.

### 3. Ayarlar

Sıcaklık eşikleri, gece saatleri ve bekleme süreleri `hub/config.json` içindedir. Değiştirdikten sonra: `sudo systemctl restart smartroom-hub`

Sorun olursa kayıtlara bak: `journalctl -u smartroom-hub -f`

## Sınırlar

- Panelin şifresi yoktur, aynı ağdaki herkes kullanabilir. Modemden 8080 ya da 1883 portunu dışarı açma. Yalnızca Pi'den açılsın istersen `"http_host": "127.0.0.1"` yap.
- MQTT trafiği ev ağında şifrelenmeden gider (TLS yok).
- Ortam ışığı lüks değil, 0-100 arası göreli bir değerdir. `dark_lux_pct` eşiğini kendi odana göre ayarla.
- PIR hareketi algılar, varlığı değil. Kıpırdamadan oturursan ışık sönebilir.
- MQTT'ye ulaşılamazken yeniden bağlanma denemeleri butonları birkaç saniye geciktirebilir.
- Şimdilik tek oda düğümü desteklenir.

## Test

```
cd hub
pip install -r requirements.txt
python3 -m unittest -v
```

Kendi broker'ını ESP32 olmadan denemek için: `python3 sim.py --host <pi-adresi> --user smartroom --password <şifre>`

---

Oda görüntüleri programın kendisinden, simülasyon verisiyle alındı.
