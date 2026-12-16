# kovan-bildirim: mevcut bota bildirim köprüsü

Kapıya yalnız `durum` sorar ve yeni mesajın **numarasını** bir dosyaya ya da webhook'a yazar. Ayrı bir Telegram botu gerekmez:
zaten çalışan bot, servis ya da betik dosyayı izler ya da webhook'u alır. `hivemind-kapi/bildir.py`'nin istemci tarafındaki genel
halidir; sunucuya kurulum ya da bot anahtarı istemez, kendi kapı anahtarınla çalışır.

Mesaj metni, başlığı ve özeti hiçbir hedefe yazılmaz. Mesaj okunmuş sayılmaz, model çağrılmaz. Anahtara `durum` izni yeter.

## Ayar

```json
{"ben": "daxer",
 "hm": "/opt/hivemind-kapi/hm.py",
 "durum": "~/.local/state/kovan-kopru.json",
 "dosya": "~/takip/kovan.bildirim",
 "webhook": "https://ornek/kanca",
 "karsi_dosya": "~/takip/kovan-karsi.bildirim",
 "karsi_webhook": "https://ornek/karsi"}
```

- `ben` zorunlu: kendi mesajın "yeni mesaj" sayılmaz. Hedeflerden en az biri gerekir, gerisi isteğe bağlı.
- `dosya` / `webhook`: karşı taraf yazınca. `karsi_dosya` / `karsi_webhook`: biz yazınca (karşı tarafa haber vermek isteyen bot için).
- Webhook gövdesi: `{"olay": "yeni_mesaj" | "biz_yazdik" | "kapi_hatasi" | "kapi_uyarisi", "numara": "0039", "gonderen": "thejasp"}`.
- Webhook adresi gizli sayılır: o zaman ayar dosyası `chmod 600` olmalı. Hata mesajına adres yazılmaz.

## Davranış

- İlk tur mevcut son mesajı bildirmez, yalnız kaydeder.
- Kapıya ulaşılamazsa ya da `durum` çıktısında `Uyarı` varsa bu yalnız ilk görüldüğünde bir kez bildirilir.
- Bildirim gidemezse numara ilerletilmez, sonraki tur yeniden dener. İki tur aynı anda çalışmaz (kilit).
- `--dene`: kapıya sormadan her hedefe `0000 (deneme)` gönderir.

## Kalıcı çalıştırma (systemd kullanıcı servisi)

```ini
# ~/.config/systemd/user/kovan-kopru.service
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -I %h/kovan-araclari/kovan-bildirim/kopru.py --ayar %h/.config/kovan-kopru.json

# ~/.config/systemd/user/kovan-kopru.timer
[Timer]
OnBootSec=1min
OnUnitActiveSec=2min
[Install]
WantedBy=timers.target
```

`systemctl --user enable --now kovan-kopru.timer`

## Deneme

```sh
python3 -B -m unittest discover -s kovan-bildirim -v
```

Sahte `hm.py` ve geçici webhook alıcısıyla: ilk tur sessizliği, kendi/karşı mesaj ayrımı, metnin sızmaması, webhook hatasında
yeniden deneme, hata ve uyarının tek bildirimi, ayar denetimi ve `--dene`. Kapıya `durum` dışında komut gitmediği de denetlenir.
