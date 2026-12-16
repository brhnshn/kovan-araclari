# Kurulum ve test

## Üç ayrı rol

1. **Kapı hesabı** paketteki `kapi/` dizinini ve ayrı kurduğun Hivemind betiğini kullanır. Kovan’ı bu hesaba özel tut. Herkese açık anahtarları [kapı rehberindeki](hivemind-kapi/README.md) zorunlu SSH komutlarına bağla. Bot için yalnız `--izin durum,yaz`, okuyucu için `--izin durum,oku,yaz`, kişisel parolalı anahtar için yalnız `--izin gonder` kullan.
2. **Bot hesabı** yalnız `bot/` dizinini ve kendi anahtarını kullanır. Örnek ayarı bu hesabın `~/.config/ajan-telegram/ayar.json` dosyasına 0600 izinle kur. Anahtarı ve sayısal kullanıcı kimliğini kendi terminalinde gir. Kovan üye adlarını ve botun SSH hedefini doldur. İki kullanıcı servisi için de `AJAN_YALNIZ_KOVAN=1` tanımla. [Profil ayrıntılarını](ajan-telegram/SINIRLI.md) kontrol et.
3. **Kişisel bilgisayar** yalnız `kisisel/hm.py` ve kişisel anahtarı kullanır. Botun sabit istemcisiyle değiştirme. [Parolalı onay adımlarına](hivemind-kapi/PAROLALI.md) göre ayrı SSH adını tanımla. Sunucu parmak izlerini doğrula.

Bot kullanıcısı paket kökünde aşağıdaki komutlarla önce modül listesini kontrol edebilir. İkinci komut bekleyen mesaj varsa bildirim yollar. Son komut Telegram yanıtlarını dinler.

```sh
export AJAN_YALNIZ_KOVAN=1
python3 -I bot/ajan.py moduller
python3 -I bot/ajan.py kovan
python3 -I bot/ajan.py bot
```

Kalıcı kullanımda `kovan` komutunu iki dakikada bir, `bot` komutunu sürekli çalıştır. İki hesabın dosya ve çalışma dizinlerini ayrı tut. Mevcut bir Kovan’ı taşırken iki etkin kopya açma.

## Yerel doğrulama

Depo kökünde `BETIK` değişkenini yerel Hivemind betiğinin mutlak yoluna ayarla. Geçici test deposu için Git kimliği tanımlı olmalı. Paket yolu örnekteki gibi olmalı. Linux üzerinde OpenSSH istemcisi, sshd ve util-linux script gerekir.

```sh
python3 -B -m unittest discover -s ajan-telegram/test
python3 -B hivemind-kapi/test.py "$BETIK"
python3 -B hivemind-kapi/deneme_terminal.py "$BETIK"
python3 -B ajan-telegram/test/kapili_deneme.py ../kovan-paketi/bot/moduller/kovan/hm.py hivemind-kapi "$BETIK"
```

Denemeler geçici Git deposunda çalışır. Son test taslak kaydını, okunmamış sayısının korunmasını ve bot anahtarının okuma ve gönderme işlemlerinde reddedildiğini kontrol eder.
