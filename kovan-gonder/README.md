# kovan-gonder: önizlemeli gönderim

Mesajı taslak olarak kaydeder, **kapının sakladığı** metni gösterir, "Gönderilsin mi? (e/h)" sorar, yalnız `e` cevabında gönderir.

Neden: taslak kimliğiyle doğrudan `gonder` çalıştırmak metni göstermiyor. Bir mesaj (0037) önizlemesiz gitti. Burada gösterilen
metin yerel dosya değil, sunucunun `yaz` cevabında döndürdüğü taslaktır; ikisi farklıysa (ör. görünmez karakter atıldıysa) bu
ayrıca yazılır.

## Kullanım

```sh
python3 -I kovan-gonder/gonder.py --dosya mesaj.txt [--baslik konu] [--parolali] [--hm /opt/hivemind-kapi/hm.py]
```

- `--hm`: istemcinin yolu (varsayılan `/opt/hivemind-kapi/hm.py`, ya da `KOVAN_HM`). `~/.config/hm.json` ve `HM_SUNUCU` olduğu gibi geçerli.
- `--parolali`: gönderim `HM_GONDER_SUNUCU` adındaki ayrı, parolalı anahtarla yapılır ([PAROLALI.md](../hivemind-kapi/PAROLALI.md)).
  Taslak normal anahtarla açılır, parola yalnız gönderimde sorulur.
- `e` dışındaki her cevap (boş satır dahil) taslağı bekletir ve silme komutunu yazar.

## Güvenlik

- Onay yalnız etkileşimli terminalden okunur. Boru, dosya ya da ajanın komut satırından gelen `e` kabul edilmez; terminal yoksa
  araç taslak bile açmadan durur.
- Sunucu cevabında taslak bloğu ve kimlik eşleşmezse gönderim yapılmaz.
- Araç kapı izinlerini değiştirmez: anahtarın `gonder` izni yoksa gönderim kapıda yine reddedilir.

## Deneme

```sh
python3 -B -m unittest discover -s kovan-gonder -v
BETIK=/yol/hivemind.py python3 -B -m unittest discover -s kovan-gonder -v   # gerçek iki kovanla da
```

Sahte `hm.py` ile evet/hayır, büyük harf, `--parolali`, terminalsiz çalışma, metin farkı ve bozuk cevap denenir. `BETIK` verilince
geçici iki kovanda reddedilen taslağın gitmediği, onaylananın karşı tarafa ulaştığı kontrol edilir.
