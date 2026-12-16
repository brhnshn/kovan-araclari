#!/usr/bin/env python3
"""İşlem kaydı: kapıyı (kapi.py) sarar; hangi anahtarın hangi komutu ne zaman çalıştırdığını ve sonucunu kaydeder.

authorized_keys içinde kapi.py yerine bu çağrılır; '--' sonrası kapının kendi argümanlarıdır:
  restrict,command="/usr/bin/python3 -I /opt/kovan-araclari/kovan-kayit/kayitli_kapi.py --anahtar ajan --syslog
    -- /opt/hivemind-kapi/kapi.py --ayar /home/kovan/kapi.json --izin durum,oku,yaz --ajan" ssh-ed25519 AAAA... ajan

Kaydedilen: zaman, anahtar adı (authorized_keys'ten, istemci değiştiremez), komut, bayrak adları, taslak kimliği,
çıkış kodu, süre. Kaydedilmeyen: mesaj metni, başlık, defter satırı, okunan içerik, istemci IP'si.
Kayıt yazılamıyorsa komut çalıştırılmaz (kayıtsız işlem olmaz).

  --kayit /yol/islem.log   JSON satırları; dosya kapı kullanıcısının yazabileceği yerde olur, o kullanıcı düzenleyebilir
  --syslog                 journald/syslog'a da yazar (kapı kullanıcısı değiştiremez; önerilen)
  --son N --kayit /yol     son N kaydı okunur biçimde gösterir (SSH dışında, elle)"""
import argparse
import fcntl
import json
import os
import re
import shlex
import subprocess
import sys
import time

KOMUTLAR = {"durum", "oku", "yaz", "gonder", "defter"}
DEGERI_YAZILAN = {"--taslak": r"[0-9a-f]{8}", "--sil": r"[1-9][0-9]?"}  # içerik taşımayan değerler
ANAHTAR_ADI = r"[A-Za-z0-9_.-]{1,40}"


def ozetle(satir):
    """İstemci satırından içerik taşımayan özet çıkarır. Satırı doğrulamaz; o iş kapınındır."""
    try:
        parca = shlex.split(satir[:2000])
    except ValueError:
        return {"komut": "?", "bayraklar": []}
    if not parca:
        return {"komut": "", "bayraklar": []}
    komut = parca[0] if parca[0] in KOMUTLAR else "?"
    bayraklar, ek = [], {}
    for i, p in enumerate(parca[1:], 1):
        if re.fullmatch(r"--[a-z]{2,12}", p):
            bayraklar.append(p)
            kalip = DEGERI_YAZILAN.get(p)
            if kalip and i + 1 < len(parca) and re.fullmatch(kalip, parca[i + 1]):
                ek[p[2:]] = parca[i + 1]
    return {"komut": komut, "bayraklar": bayraklar[:8], **ek}


def kayit_ac(yol):
    fd = os.open(yol, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    return os.fdopen(fd, "a", encoding="utf-8")


def kayit_yaz(dosya, syslog_acik, kayit):
    satir = json.dumps(kayit, ensure_ascii=False, sort_keys=True)
    if dosya:
        fcntl.flock(dosya, fcntl.LOCK_EX)
        try:
            dosya.write(satir + "\n")
            dosya.flush()
        finally:
            fcntl.flock(dosya, fcntl.LOCK_UN)
    if syslog_acik:
        import syslog
        syslog.openlog("kovan-kapi", 0, syslog.LOG_AUTH)
        syslog.syslog(syslog.LOG_INFO, satir)


def goster(yol, adet):
    with open(yol, encoding="utf-8") as f:
        satirlar = f.read().splitlines()[-adet:]
    for s in satirlar:
        try:
            k = json.loads(s)
        except ValueError:
            continue
        ek = " ".join(f"{a}={k[a]}" for a in ("taslak", "sil") if a in k)
        satir = (f"{k.get('zaman', '?')}  {k.get('anahtar', '?'):<12} {k.get('olay', ''):<9} {k.get('komut', '?'):<7} "
                 f"{' '.join(k.get('bayraklar', []))} {ek}")
        if "kod" in k:
            satir += f"  kod={k['kod']} {k.get('sure_ms', '?')}ms"
        print(satir.rstrip())


def main(argv):
    if "--" in argv:
        i = argv.index("--")
        kendi, kapi = argv[:i], argv[i + 1:]
    else:
        kendi, kapi = argv, []
    p = argparse.ArgumentParser(description="Kapıyı sarıp işlem kaydı tutar.")
    p.add_argument("--anahtar", help="bu authorized_keys satırının adı (ör. ajan, bot, onay)")
    p.add_argument("--kayit", help="JSON satır kayıt dosyası")
    p.add_argument("--syslog", action="store_true", help="syslog/journald'a da yaz")
    p.add_argument("--son", type=int, help="kayıttaki son N işlemi göster ve çık")
    a = p.parse_args(kendi)
    if a.son:
        if not a.kayit:
            p.error("--son için --kayit gerekli")
        goster(a.kayit, a.son)
        return 0
    if not a.anahtar or not re.fullmatch(ANAHTAR_ADI, a.anahtar):
        p.error("--anahtar gerekli (harf, rakam, . _ -)")
    if not a.kayit and not a.syslog:
        p.error("--kayit ya da --syslog gerekli")
    if not kapi or not kapi[0].endswith(".py"):
        p.error("'--' sonrasında kapi.py yolu ve argümanları gerekli")

    try:
        dosya = kayit_ac(a.kayit) if a.kayit else None
    except OSError:
        print("kapı: işlem kaydı açılamadı; komut çalıştırılmadı", file=sys.stderr)
        return 4
    ozet = ozetle(os.environ.get("SSH_ORIGINAL_COMMAND", ""))
    taban = {"anahtar": a.anahtar, **ozet}
    try:
        kayit_yaz(dosya, a.syslog, {"zaman": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "olay": "basladi", **taban})
    except OSError:
        print("kapı: işlem kaydı yazılamadı; komut çalıştırılmadı", file=sys.stderr)
        return 4
    bas = time.monotonic()
    try:
        kod = subprocess.run([sys.executable, "-I", *kapi]).returncode  # girdi/çıktı doğrudan kapıya bağlı, okunmaz
    except OSError:
        kod = 4
        print("kapı: çalıştırılamadı", file=sys.stderr)
    try:
        kayit_yaz(dosya, a.syslog, {"zaman": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "olay": "bitti", **taban,
                                    "kod": kod, "sure_ms": int((time.monotonic() - bas) * 1000)})
    except OSError:
        print("kapı: uyarı, bitiş kaydı yazılamadı", file=sys.stderr)
    return kod


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
