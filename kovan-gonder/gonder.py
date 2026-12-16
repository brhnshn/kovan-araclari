#!/usr/bin/env python3
"""Önizlemeli gönderim: mesajı taslak olarak kaydeder, sunucunun sakladığı metni gösterir, onay alınca gönderir.

  python3 -I gonder.py --dosya mesaj.txt [--baslik konu] [--parolali] [--hm /opt/hivemind-kapi/hm.py]

1. `hm.py yaz` ile taslak açılır. Gösterilen metin yerel dosya değil, kapının sakladığı taslaktır.
2. Yerel metinle saklanan metin farklıysa (ör. görünmez karakter atıldıysa) bu açıkça yazılır.
3. "Gönderilsin mi? (e/h)" sorusuna yalnız "e" gönderir. Başka her cevap taslağı bekletir.
4. `--parolali` ile gönderim, HM_GONDER_SUNUCU'daki ayrı parolalı anahtardan yapılır (PAROLALI.md).

Soru yalnız etkileşimli terminalden okunur: borudan, dosyadan ya da ajanın komut satırından gelen "e" kabul edilmez."""
import argparse
import os
import re
import subprocess
import sys

TASLAK = re.compile(r"^--- TASLAK (?P<kimlik>[0-9a-f]{8}) \|[^\n]*---\n(?P<metin>.*?)\n?--- TASLAK SONU ---$", re.M | re.S)
KIMLIK = re.compile(r"^Taslak kimliği: ([0-9a-f]{8})\b", re.M)
ATILAN = re.compile(r"^Not: taslaktan \d+ [^\n]*çıkarıldı[^\n]*$", re.M)
VARSAYILAN_HM = "/opt/hivemind-kapi/hm.py"


class Dur(Exception):
    pass


def hm_komutu(hm):
    return [sys.executable, "-I", hm]


def taslak_ac(hm, metin, baslik):
    arg = ["yaz", "--dosya", "-"] + (["--baslik", baslik] if baslik else [])
    r = subprocess.run(hm_komutu(hm) + arg, input=metin.encode("utf-8"), capture_output=True, timeout=180)
    cikti = r.stdout.decode("utf-8", "replace")
    if r.returncode:
        raise Dur("taslak açılamadı:\n" + r.stderr.decode("utf-8", "replace").strip())
    kimlik, blok = KIMLIK.search(cikti), TASLAK.search(cikti)
    if not kimlik or not blok or blok["kimlik"] != kimlik[1]:
        raise Dur("sunucunun cevabında taslak metni bulunamadı; gönderim yapılmadı. Çıktı:\n" + cikti.strip())
    return kimlik[1], blok["metin"], ATILAN.search(cikti)


def normal(metin):
    return metin.replace("\r\n", "\n").strip("\n")


def sor(istem):
    if not sys.stdin.isatty():
        raise Dur("onay yalnız etkileşimli terminalden alınır; taslak bekliyor")
    print(istem, end="", flush=True)
    cevap = sys.stdin.readline()
    if not cevap:
        return ""
    return cevap.strip().lower()


def main(argv=None):
    p = argparse.ArgumentParser(description="Taslağı göster, onay al, gönder.")
    p.add_argument("--dosya", required=True, help="mesaj dosyası ('-' olmaz: standart girdi onaya ayrıldı)")
    p.add_argument("--baslik")
    p.add_argument("--parolali", action="store_true", help="gönderimi HM_GONDER_SUNUCU'daki parolalı anahtarla yap")
    p.add_argument("--hm", default=os.environ.get("KOVAN_HM", VARSAYILAN_HM), help="hm.py yolu")
    a = p.parse_args(argv)
    if a.dosya == "-":
        raise Dur("--dosya bir dosya olmalı; standart girdi onay için kullanılıyor")
    if not sys.stdin.isatty():
        raise Dur("etkileşimli terminal gerekli; hiçbir şey yapılmadı")
    with open(a.dosya, encoding="utf-8") as f:
        yerel = f.read()
    if not yerel.strip():
        raise Dur("mesaj boş")

    kimlik, saklanan, atilan = taslak_ac(a.hm, yerel, a.baslik)
    print(f"--- TASLAK {kimlik}{' | başlık: ' + a.baslik if a.baslik else ''} | {len(saklanan)} karakter ---")
    print(saklanan)
    print("--- TASLAK SONU ---")
    if atilan:
        print("Dikkat: " + atilan[0][len("Not: "):])
    if normal(saklanan) != normal(yerel):
        print("Dikkat: saklanan metin dosyadakinden farklı. Gönderilecek olan yukarıdaki metindir.")

    if sor("Gönderilsin mi? (e/h) ") != "e":
        print(f"Gönderilmedi. Taslak bekliyor: {kimlik}")
        print(f"Silmek için: hm.py gonder --taslak {kimlik} --iptal{' --parolali' if a.parolali else ''}")
        return 1
    komut = hm_komutu(a.hm) + ["gonder", "--taslak", kimlik] + (["--parolali"] if a.parolali else [])
    return subprocess.run(komut).returncode  # parolalı yolda ssh parolayı bu terminalden ister


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Dur as e:
        print(f"kovan-gonder: {e}", file=sys.stderr)
        sys.exit(2)
    except (OSError, UnicodeDecodeError, subprocess.TimeoutExpired) as e:
        print(f"kovan-gonder: çalıştırılamadı ({type(e).__name__}: {e})", file=sys.stderr)
        sys.exit(4)
