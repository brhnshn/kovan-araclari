# kovan-kayit: işlem kaydı

Kapıyı (`hivemind-kapi/kapi.py`) sarar. Hangi anahtarın hangi komutu ne zaman çalıştırdığını ve sonucunu kaydeder.
Neden: ajan anahtarı artık gönderebiliyor (`--ajan`, `ajan_gonderebilir`); kimin ne yaptığı sonradan görülebilmeli.

**Kaydedilen:** zaman, anahtar adı, komut, bayrak adları, taslak kimliği, `defter --sil` sırası, çıkış kodu, süre.
**Kaydedilmeyen:** mesaj metni, başlık, defter satırı, okunan içerik, istemci IP'si. Girdi ve çıktı doğrudan kapıya bağlıdır, sargı okumaz.

## Kurulum

`authorized_keys` satırında `kapi.py` yerine sargı çağrılır; `--` sonrası kapının kendi argümanlarıdır:

```text
restrict,command="/usr/bin/python3 -I /opt/kovan-araclari/kovan-kayit/kayitli_kapi.py --anahtar ajan --syslog -- /opt/hivemind-kapi/kapi.py --ayar /home/kovan/kapi.json --izin durum,oku,yaz --ajan" ssh-ed25519 AAAA... ajan
```

- `--anahtar`: bu satırın adı (ör. `ajan`, `bot`, `onay`). `authorized_keys`'ten gelir, istemci değiştiremez.
- `--syslog`: journald'a yazar (`journalctl -t kovan-kapi`). Kapı kullanıcısı bu kaydı değiştiremez; önerilen budur.
- `--kayit /yol/islem.log`: JSON satırları (0600). Dosya kapı kullanıcısının yazabileceği yerde durduğu için o kullanıcı
  düzenleyebilir; yalnız kolaylık içindir.
- Her işlem için iki satır yazılır: `basladi` ve `bitti`. Kayıt açılamaz ya da yazılamazsa komut çalıştırılmaz. Kayıt dosyası
  bağlantıysa (symlink) açılmaz.

Sargı ve kapı dosyaları root'a ait olmalı, kapı kullanıcısı değiştirememeli.

## Okuma

```sh
python3 -I kovan-kayit/kayitli_kapi.py --son 20 --kayit /yol/islem.log
journalctl -t kovan-kapi --since today
```

## Deneme

```sh
python3 -B -m unittest discover -s kovan-kayit -v
BETIK=/yol/hivemind.py python3 -B -m unittest discover -s kovan-kayit -v   # alt modüldeki gerçek kapi.py ile de
```

Özetin içerik taşımadığı, girdi/çıktı/kodun aynen geçtiği, kayıt açılamazsa kapının çalışmadığı, bağlantı dosyasına
yazılmadığı ve `--son` çıktısı denenir. `BETIK` verilince gerçek kapıda izinsiz `gonder` reddi ve kaydı da denetlenir.
