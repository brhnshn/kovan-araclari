"""Sınırlı bot, sunucu kapısı ve kişisel istemciyi yeni bir dizine hazırlar."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys

KOK = Path(__file__).resolve().parent
BOT = KOK / "ajan-telegram"
KAPI = KOK / "hivemind-kapi"


def hazirla(hedef):
    durum = subprocess.check_output(["git", "submodule", "status"], cwd=KOK, text=True).splitlines()
    if len(durum) != 2 or any(not s.startswith(" ") for s in durum):
        raise SystemExit("Önce git submodule update --init --recursive çalıştır.")
    for depo in (BOT, KAPI):
        if subprocess.check_output(["git", "status", "--porcelain"], cwd=depo):
            raise SystemExit(f"Yerel değişiklikleri kontrol et: {depo.name}")
    sys.path.insert(0, str(BOT))
    import kur
    from moduller.kovan import KAPI as sabit

    hm = subprocess.check_output(["git", "show", sabit["surum"] + ":hm.py"], cwd=KAPI)
    if hashlib.sha256(hm).hexdigest() != sabit["hm_sha256"]:
        raise SystemExit("Bot istemcisinin özeti uyuşmadı.")
    if hedef.exists() or hedef.is_symlink():
        raise SystemExit("Çıktı dizini mevcut. Yeni bir yol seç.")
    hedef.mkdir(mode=0o700)
    istemci = hedef / "bot/moduller/kovan/hm.py"
    istemci.parent.mkdir(parents=True)
    istemci.write_bytes(hm)
    kur.KURULUM = str(hedef / "bot")
    kur.kopyala({"ozellikler": {"kovan": True}, "kovan": {"istemci": "kapi"}})
    for ad, betik in (("kapi", "kapi.py"), ("kisisel", "hm.py")):
        (hedef / ad).mkdir()
        for dosya in (betik, "LICENSE"):
            shutil.copyfile(KAPI / dosya, hedef / ad / dosya)
    shutil.copyfile(BOT / "ornekler/kovan-sinirli.json", hedef / "ayar.ornek.json")
    print("Hazır. Etkinleştirme adımları KURULUM.md dosyasında.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Kullanım: python3 -IB paketle.py YENİ_DİZİN")
    hazirla(Path(sys.argv[1]).resolve())
