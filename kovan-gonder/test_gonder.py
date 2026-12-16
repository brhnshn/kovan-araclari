#!/usr/bin/env python3
"""gonder.py denemeleri. Sahte hm.py ile her zaman çalışır. BETIK=/yol/hivemind.py verilirse gerçek iki kovanla da dener.

  python3 -B -m unittest discover -s kovan-gonder"""
import json
import os
import pty
import re
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest

BURASI = os.path.dirname(os.path.abspath(__file__))
GONDER = os.path.join(BURASI, "gonder.py")

SAHTE_HM = textwrap.dedent("""\
    import json, os, sys
    kayit = os.environ["SAHTE_KAYIT"]
    with open(kayit, "a") as f:
        f.write(json.dumps(sys.argv[1:]) + "\\n")
    if sys.argv[1] == "yaz":
        metin = sys.stdin.read().strip()
        if os.environ.get("SAHTE_DEGISTIR"):
            metin = metin.replace("\\u200b", "")
        print("--- TASLAK 0123abcd | hat | %d karakter | henüz gönderilmedi ---" % len(metin))
        print(metin)
        print("--- TASLAK SONU ---")
        if os.environ.get("SAHTE_DEGISTIR"):
            print("Not: taslaktan 1 görünmez ya da denetim karakteri çıkarıldı.")
        print("Taslak kimliği: 0123abcd. Kullanıcı bu metni görüp onayladıktan sonra 'gonder' ile gönderilir.")
    elif sys.argv[1] == "gonder":
        print("Gönderildi: 0040-daxer")
    """)


def terminalde(komut, cevap, ortam, sure=20):
    """Komutu sahte bir terminalde çalıştırır, soruyu görünce cevabı yazar; (çıkış kodu, çıktı)."""
    ana, uc = pty.openpty()
    s = subprocess.Popen(komut, stdin=uc, stdout=uc, stderr=uc, env=ortam, close_fds=True)
    os.close(uc)
    cikti, yazildi, son = b"", False, time.monotonic() + sure
    while time.monotonic() < son:
        try:
            parca = os.read(ana, 4096)
        except OSError:
            break
        if not parca:
            break
        cikti += parca
        if not yazildi and b"(e/h)" in cikti:
            os.write(ana, cevap.encode() + b"\n")
            yazildi = True
    os.close(ana)
    return s.wait(timeout=sure), cikti.decode("utf-8", "replace")


class SahteHm(unittest.TestCase):
    def setUp(self):
        self.g = tempfile.TemporaryDirectory()
        d = self.g.name
        self.hm = os.path.join(d, "hm.py")
        with open(self.hm, "w") as f:
            f.write(SAHTE_HM)
        self.kayit = os.path.join(d, "kayit")
        self.mesaj = os.path.join(d, "mesaj.txt")
        with open(self.mesaj, "w", encoding="utf-8") as f:
            f.write("Merhaba Yoldaş\nikinci satır `id` $(id)\n")
        self.ortam = dict(os.environ, SAHTE_KAYIT=self.kayit)

    def tearDown(self):
        self.g.cleanup()

    def cagrilar(self):
        try:
            with open(self.kayit) as f:
                return [json.loads(s)[0] for s in f]
        except OSError:
            return []

    def calistir(self, cevap, *ek, ortam=None):
        return terminalde([sys.executable, "-I", GONDER, "--hm", self.hm, "--dosya", self.mesaj, *ek], cevap, ortam or self.ortam)

    def test_evet_gonderir_ve_once_metni_gosterir(self):
        kod, cikti = self.calistir("e")
        self.assertEqual(kod, 0, cikti)
        self.assertLess(cikti.index("ikinci satır `id` $(id)"), cikti.index("(e/h)"))
        self.assertIn("Gönderildi: 0040-daxer", cikti)
        self.assertEqual(self.cagrilar(), ["yaz", "gonder"])

    def test_hayir_gondermez(self):
        for cevap in ("h", "", "evet", "E e"):
            with self.subTest(cevap=cevap):
                os.path.exists(self.kayit) and os.remove(self.kayit)
                kod, cikti = self.calistir(cevap)
                self.assertEqual(kod, 1, cikti)
                self.assertIn("Taslak bekliyor: 0123abcd", cikti)
                self.assertEqual(self.cagrilar(), ["yaz"])

    def test_buyuk_harf_e_kabul(self):
        kod, _ = self.calistir("E")
        self.assertEqual(kod, 0)
        self.assertEqual(self.cagrilar(), ["yaz", "gonder"])

    def test_parolali_bayragi_gecer(self):
        kod, _ = self.calistir("e", "--parolali")
        self.assertEqual(kod, 0)
        with open(self.kayit) as f:
            son = json.loads(f.read().splitlines()[-1])
        self.assertEqual(son, ["gonder", "--taslak", "0123abcd", "--parolali"])

    def test_terminal_yoksa_hicbir_sey_yapmaz(self):
        r = subprocess.run([sys.executable, "-I", GONDER, "--hm", self.hm, "--dosya", self.mesaj],
                           input="e\n", capture_output=True, text=True, env=self.ortam)
        self.assertEqual(r.returncode, 2)
        self.assertIn("etkileşimli terminal", r.stderr)
        self.assertEqual(self.cagrilar(), [])

    def test_saklanan_metin_farkliysa_uyarir(self):
        with open(self.mesaj, "w", encoding="utf-8") as f:
            f.write("gizli\u200bkarakter")
        kod, cikti = self.calistir("h", ortam=dict(self.ortam, SAHTE_DEGISTIR="1"))
        self.assertEqual(kod, 1)
        self.assertIn("saklanan metin dosyadakinden farklı", cikti)
        self.assertIn("Dikkat: taslaktan 1", cikti)

    def test_cevapta_taslak_yoksa_gondermez(self):
        with open(self.hm, "w") as f:
            f.write("import json, os, sys\nopen(os.environ['SAHTE_KAYIT'], 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
                    "print('Taslak kimliği: 0123abcd.')\n")
        kod, cikti = self.calistir("e")
        self.assertEqual(kod, 2)
        self.assertIn("taslak metni bulunamadı", cikti)
        self.assertEqual(self.cagrilar(), ["yaz"])


@unittest.skipUnless(os.environ.get("BETIK"), "gerçek deneme için BETIK=/yol/hivemind.py ver")
class GercekKovan(unittest.TestCase):
    """Gerçek hivemind.py ile: hm.py yerine kovanı doğrudan çağıran küçük bir istemci kullanılır."""

    def test_onayla_gider_reddedince_gitmez(self):
        betik = os.path.abspath(os.environ["BETIK"])
        with tempfile.TemporaryDirectory() as d:
            def k(*a, **kw):
                return subprocess.run([sys.executable, "-I", betik, *a], capture_output=True, text=True, **kw)
            subprocess.run(["git", "init", "-q", "--bare", d + "/depo.git"], check=True)
            for ad, uye, karsi in (("a", "ali", "veli"), ("b", "veli", "ali")):
                k("kur", "--kovan", f"{d}/{ad}", "--ad", uye, "--adres", d + "/depo.git").check_returncode()
                k("onayla", "--kovan", f"{d}/{ad}", "--uye", karsi).check_returncode()
            hm = os.path.join(d, "hm.py")
            with open(hm, "w") as f:
                f.write(f"import subprocess, sys\nsys.exit(subprocess.run([sys.executable, '-I', {betik!r}, sys.argv[1], "
                        f"'--kovan', {d + '/a'!r}, *sys.argv[2:]]).returncode)\n")
            mesaj = os.path.join(d, "m.txt")
            for cevap, metin in (("h", "bu gitmemeli"), ("e", "bu gitmeli")):
                with open(mesaj, "w", encoding="utf-8") as f:
                    f.write(metin)
                kod, cikti = terminalde([sys.executable, "-I", GONDER, "--hm", hm, "--dosya", mesaj], cevap, dict(os.environ))
                self.assertIn(metin, cikti.split("(e/h)")[0])
                self.assertEqual(kod, 0 if cevap == "e" else 1, cikti)
            gelen = k("oku", "--kovan", d + "/b", "--hepsi").stdout
            self.assertIn("bu gitmeli", gelen)
            self.assertNotIn("bu gitmemeli", gelen)
            self.assertTrue(re.search(r"Bekleyen taslak: 1", k("durum", "--kovan", d + "/a").stdout))


if __name__ == "__main__":
    unittest.main(verbosity=2)
