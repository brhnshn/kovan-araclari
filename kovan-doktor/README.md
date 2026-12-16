# kovan-doktor: kurulum ve sağlık denetimi

Kapılı kurulumu tek komutla denetler. **Yalnız okur:** dosya, izin, ayar ve anahtar değiştirmez; mesaj okumaz, göndermez.
Neden: kapılı düzene geçişte yanlış port, salt okunur deploy key ve eksik anahtarlık tek tek, elle bulundu.

## Sunucu (kapının durduğu makine)

```sh
sudo python3 -I kovan-doktor/doktor.py sunucu [--ag] [--kullanici kovan] [--kapi-dizini /opt/hivemind-kapi]
     [--ayar ~kovan/kapi.json] [--yetkili ~kovan/.ssh/authorized_keys] [--bildirim-ayar YOL] [--zamanlayici hivemind-bildir.timer]
     [--ara /home /root]
```

| Denetim | Neye bakar |
| --- | --- |
| kullanıcı | var mı, root değil mi, kabuğu `nologin` değil mi (zorunlu komut kabukla başlar), yetkili gruplarda mı, ev dizini 700 mü |
| kapi.json | `betik` ve `kovan` alanları, kimin yazabildiği, `ajan_gonderebilir` gerçek `true` mu (`"true"` açmaz) |
| kapı dosyaları | dizin, `kapi.py`, `hm.py` ve `hivemind.py` root'a ait mi, başkası ya da kapı kullanıcısı yazabiliyor mu |
| authorized_keys | her satırın parmak izi ve **gerçekte** hangi komutlara izin verdiği (`--ajan` ve `ajan_gonderebilir` hesaba katılır), zorunlu komutsuz ya da `restrict`siz satırlar, kapının tanımadığı izinler, işlem kaydı sargısı |
| kovan klonu | `origin` adresi; `--ag` ile kovan kullanıcısının depoya yazabildiği (`push --dry-run`, hiçbir şey gönderilmez; salt okunur deploy key burada çıkar) |
| ikinci klon | `--ara` köklerinde aynı depoyu gösteren başka klon (adres biçimi fark etmez: `git@`, `https://`, `ssh://`) |
| bildirim | `bildir.json` 600 mü, zamanlayıcı etkin mi |

Root olmadan da çalışır; okuyamadığı dosyayı uyarı olarak yazar.

## İstemci (kapıyı kullanan makine)

```sh
python3 -I kovan-doktor/doktor.py istemci [--hm /opt/hivemind-kapi/hm.py] [--sunucu AD] [--gonder-sunucu AD] [--zamanlayici kovan-kopru.timer]
```

- SSH adının çözümü (kullanıcı, sunucu, **port**), anahtar dosyası ve izni, `IdentitiesOnly`, known_hosts kaydı.
- `hm.py durum` gerçekten çalışıyor mu; çalışmıyorsa nedenine göre ipucu (port, yetki, sunucu anahtarı).
- `--gonder-sunucu` (ya da `HM_GONDER_SUNUCU`): gönderim anahtarı **gerçekten parolalı mı**. Parolasız ise hata.

Çıkış kodu: `0` sorun yok, `1` uyarı var, `2` hata var.

## Deneme

```sh
python3 -B -m unittest discover -s kovan-doktor -v
```

Geçici dizinlerde sahte kurulum, geçici SSH anahtarları ve sahte `hm.py` ile; root gerekmez. Satır çözümleme, adres
normalleştirme, `ajan_gonderebilir` türü, kısıtsız/bozuk satırlar, izin ve sahiplik, eksik dosyalar, ikinci klon, bildirim
ayarı, parolasız gönderim anahtarı ve bağlantı hatası ipucu denenir.
