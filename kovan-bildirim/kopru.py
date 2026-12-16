#!/usr/bin/env python3
"""Mevcut bota bildirim köprüsü: kapıya yalnız `durum` sorar, yeni mesajın numarasını bir dosyaya ya da webhook'a yazar.

Ayrı bir Telegram botu gerekmez: zaten çalışan bot, servis ya da betik dosyayı izler ya da webhook'u alır.
Mesaj metni, başlığı ve özeti hiçbir yere yazılmaz; mesaj okunmuş sayılmaz; model çağrılmaz.

  python3 -I kopru.py --ayar kopru.json [--dene]

Ayar (JSON):
  {"ben": "daxer",                                  # kendi üye adın: kendi mesajın "yeni mesaj" sayılmaz
   "hm": "/opt/hivemind-kapi/hm.py",                 # isteğe bağlı, varsayılan bu
   "durum": "~/.local/state/kovan-kopru.json",       # isteğe bağlı, son bildirilen numara
   "dosya": "~/takip/kovan.bildirim",                # gelen mesaj için satır eklenir (isteğe bağlı)
   "webhook": "https://ornek/kanca",                 # gelen mesaj için JSON POST (isteğe bağlı)
   "karsi_dosya": "~/takip/kovan-karsi.bildirim",    # biz yazınca satır eklenir (isteğe bağlı)
   "karsi_webhook": "https://ornek/karsi"}           # biz yazınca JSON POST (isteğe bağlı)
En az bir hedef gerekir. Webhook gövdesi: {"olay": "yeni_mesaj" | "biz_yazdik" | "kapi_hatasi" | "kapi_uyarisi",
"numara": "0039", "gonderen": "thejasp"}. Hata ve uyarı yalnız ilk görüldüğünde bir kez bildirilir.
Bildirim gidemezse numara ilerletilmez: sonraki tur yeniden dener."""
import argparse
import fcntl
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

HAT = re.compile(r"^Hat: \d+ mesaj, (\d+) okunmamış[^\n]*?, son (\d{4,})-([a-z0-9-]+)", re.M)
UYARI = re.compile(r"^Uyarı", re.M)
VARSAYILAN_HM = "/opt/hivemind-kapi/hm.py"
METIN = {
    "yeni_mesaj": "Kovan: yeni mesaj {numara} ({gonderen}).",
    "biz_yazdik": "Kovan: {gonderen} yeni mesaj yazdı ({numara}).",
    "kapi_hatasi": "Kovan: kapıya ulaşılamadı.",
    "kapi_uyarisi": "Kovan: durum çıktısında uyarı var, bilgisayardan bak.",
}


def yol(deger):
    return os.path.expanduser(deger) if deger else None


def satir_ekle(dosya, metin):
    os.makedirs(os.path.dirname(dosya) or ".", exist_ok=True)
    with open(dosya, "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M ") + metin + "\n")


def post(adres, govde):
    istek = urllib.request.Request(adres, data=json.dumps(govde, ensure_ascii=False).encode("utf-8"),
                                   headers={"Content-Type": "application/json"})
    urllib.request.urlopen(istek, timeout=20).read()


def ilet(ayar, olay, numara=None, gonderen=None):
    """Olayı ilgili hedeflere iletir. Biri bile gidemezse OSError yükselir (numara ilerlemez)."""
    karsi = olay == "biz_yazdik"
    dosya, kanca = (ayar.get("karsi_dosya"), ayar.get("karsi_webhook")) if karsi else (ayar.get("dosya"), ayar.get("webhook"))
    govde = {"olay": olay, "numara": numara, "gonderen": gonderen}
    if kanca:
        post(kanca, govde)
    if dosya:
        satir_ekle(yol(dosya), METIN[olay].format(numara=numara, gonderen=gonderen))


def durum_oku(dosya):
    try:
        with open(dosya, encoding="utf-8") as f:
            veri = json.load(f)
        return veri if isinstance(veri, dict) else {}
    except (OSError, ValueError):
        return {}


def durum_yaz(dosya, veri):
    os.makedirs(os.path.dirname(dosya) or ".", exist_ok=True)
    gecici = dosya + ".yeni"
    with open(gecici, "w", encoding="utf-8") as f:
        json.dump(veri, f)
    os.replace(gecici, dosya)


def tur(ayar):
    durum_yolu = yol(ayar.get("durum") or "~/.local/state/kovan-kopru.json")
    onceki = durum_oku(durum_yolu)
    yeni = {"son": onceki.get("son"), "karsi_son": onceki.get("karsi_son"), "hata": False, "uyari": False}
    hm = ayar.get("hm") or VARSAYILAN_HM
    try:
        r = subprocess.run([sys.executable, "-I", hm, "durum"], capture_output=True, text=True, timeout=120,
                           stdin=subprocess.DEVNULL)
        cikti, kod = r.stdout, r.returncode
    except (OSError, subprocess.TimeoutExpired):
        cikti, kod = "", -1
    ilk = "son" not in onceki  # ilk turda mevcut son mesaj bildirilmez, yalnız kaydedilir
    if kod:
        yeni["hata"] = True
        if not onceki.get("hata"):
            ilet(ayar, "kapi_hatasi")
    elif UYARI.search(cikti):
        yeni["uyari"] = True
        if not onceki.get("uyari"):
            ilet(ayar, "kapi_uyarisi")
    else:
        m = HAT.search(cikti)
        if m:
            numara, gonderen = m[2], m[3]
            if gonderen == ayar["ben"]:
                if numara != onceki.get("karsi_son") and not ilk and (ayar.get("karsi_dosya") or ayar.get("karsi_webhook")):
                    ilet(ayar, "biz_yazdik", numara, gonderen)
                yeni["karsi_son"] = numara
            else:
                if m[1] != "0" and numara != onceki.get("son") and not ilk:
                    ilet(ayar, "yeni_mesaj", numara, gonderen)
                yeni["son"] = numara
    if ilk and (yeni["hata"] or yeni["uyari"]):
        del yeni["son"]  # hat henüz okunamadı: sonraki başarılı tur yine "ilk tur" sayılır
    durum_yaz(durum_yolu, yeni)
    return yeni


def ayar_oku(dosya):
    with open(dosya, encoding="utf-8") as f:
        ayar = json.load(f)
    if not isinstance(ayar, dict) or not re.fullmatch(r"[a-z0-9-]{2,24}", str(ayar.get("ben", ""))):
        raise SystemExit("kopru: ayarda geçerli bir 'ben' (üye adı) gerekli")
    if not any(ayar.get(k) for k in ("dosya", "webhook", "karsi_dosya", "karsi_webhook")):
        raise SystemExit("kopru: en az bir hedef gerekli (dosya, webhook, karsi_dosya, karsi_webhook)")
    if (ayar.get("webhook") or ayar.get("karsi_webhook")) and os.stat(dosya).st_mode & 0o077:
        raise SystemExit("kopru: webhook adresi gizli sayılır; ayar dosyası yalnız sahibine açık olmalı (chmod 600)")
    return ayar


def main(argv=None):
    p = argparse.ArgumentParser(description="Kovan numara bildirimini dosyaya ya da webhook'a köprüler.")
    p.add_argument("--ayar", required=True)
    p.add_argument("--dene", action="store_true", help="kapıya sormadan her hedefe deneme bildirimi gönder")
    a = p.parse_args(argv)
    ayar = ayar_oku(a.ayar)
    if a.dene:
        for olay in ("yeni_mesaj", "biz_yazdik"):
            ilet(ayar, olay, "0000", "deneme")
        return 0
    kilit_yolu = yol(ayar.get("durum") or "~/.local/state/kovan-kopru.json") + ".kilit"
    os.makedirs(os.path.dirname(kilit_yolu), exist_ok=True)
    with open(kilit_yolu, "a") as kilit:
        try:
            fcntl.flock(kilit, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return 0  # önceki tur sürüyor
        tur(ayar)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # webhook adresi gizli olabilir: yalnız hata türü yazılır
        sys.exit(f"kopru: {type(e).__name__}")
