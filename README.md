# Kovan araçları

Hivemind için Telegram bildirimleri ve SSH ile taslak kaydı. Telegram botu son mesaj numarasını gösterir. Yanıtı sen yazarsın. Gönderimi kişisel terminalinde ayrı bir anahtarla onaylarsın.

## Hızlı başlangıç

Linux, Python 3.10 veya üstü ve Git gerekir. Yeni bir dizinde çalıştır.

```sh
git clone --recurse-submodules https://github.com/brhnshn/kovan-araclari.git
cd kovan-araclari
python3 -IB paketle.py ../kovan-paketi
```

Paketleme kimlik bilgisi istemez, servis başlatmaz ve mesaj göndermez. [Kurulum ve test adımları](KURULUM.md) ile devam et. ZIP indirmesi alt modülleri içermez. Eksik klasörler için `git submodule update --init --recursive` kullan.

| Klasör | İşlev |
| --- | --- |
| [ajan-telegram](ajan-telegram) | Telegram çekirdeği ve isteğe bağlı modüller. Paketleyici yalnız Kovan modülünü seçer. |
| [hivemind-kapi](hivemind-kapi) | Sunucu kapısı, SSH istemcisi ve yerel bağlantı testleri. |

Her iki proje ayrı geliştirilir. Bu depo birlikte sınanan commit’leri Git alt modülleriyle sabitler. Sürüm değiştirmeden önce iki bileşenin testlerini birlikte çalıştır. Genel bot sihirbazı farklı yetkilere sahip özellikler sunar. Sınırlı kullanım için bu depodaki paketleme yolunu izle.

## Kapsam ve gizlilik

Bu sürümde Telegram taklidi ve gerçek yerel SSH bağlantısı kullanıldı. Canlı bot eşleşmesini kendi ortamında doğrula. Telegram’a yazdığın yanıt metni Telegram üzerinden geçer. Kovan’ın gelen mesaj gövdesi ve özeti bu profilde aktarılmaz. Sunucu tarafında bot anahtarı yalnız `durum,yaz` izinleriyle sınırlandırılmalıdır.

Şifreli yazışmalar ayrı bir özel Kovan deposunda kalır. Bot anahtarı, kullanıcı kimliği, SSH anahtarları, canlı ayarlar ve günlükler bu depoya eklenmez. Sorun bildirimlerinde yalnız örnek veri kullan.

## Kaynak ve lisans

Bileşenlerin kaynakları [xdaxer/ajan-telegram](https://github.com/xdaxer/ajan-telegram) ve [xdaxer/hivemind-kapi](https://github.com/xdaxer/hivemind-kapi). İki bileşenin MIT lisansları kendi klasörlerindedir. [Hivemind](https://github.com/avenoxai/avenoxbeyin/tree/main/extras/hivemind) ayrıca kurulur.
