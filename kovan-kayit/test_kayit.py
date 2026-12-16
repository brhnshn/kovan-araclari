#!/usr/bin/env python3
"""kayitli_kapi.py denemeleri. Sahte kapıyla her zaman çalışır; BETIK=/yol/hivemind.py verilirse depodaki gerçek
hivemind-kapi/kapi.py ile de (alt modül açık olmalı).

  python3 -B -m unittest discover -s kovan-kayit"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

BURASI = os.path.dirname(os.path.abspath(__file__))
SARGI = os.path.join(BURASI, "kayitli_kapi.py")
GERCEK_KAPI = os.path.join(BURASI, "..", "hivemind-kapi", "kapi.py")
sys.path.insert(0, BURASI)
sys.dont_write_bytecode = True
import kayitli_kapi  # noqa: E402

SAHTE_KAPI = ("import os, sys\n"
              "veri = sys.stdin.read()\n"
              "print('kapı çıktısı:', os.environ.get('SSH_ORIGINAL_COMMAND'), len(veri), sys.argv[1:])\n"
              "sys.exit(int(os.environ.get('SAHTE_KOD', '0')))\n")


class Ozet(unittest.TestCase):
    def test_icerik_yazilmaz(self):
        self.assertEqual(kayitli_kapi.ozetle("gonder --taslak 0123abcd"),
                         {"komut": "gonder", "bayraklar": ["--taslak"], "taslak": "0123abcd"})
        self.assertEqual(kayitli_kapi.ozetle("yaz --baslik gizli-konu"), {"komut": "yaz", "bayraklar": ["--baslik"]})
        o = kayitli_kapi.ozetle("defter --ekle 'Burhan'ın adresi şu'")
        self.assertNotIn("Burhan", json.dumps(o, ensure_ascii=False))
        self.assertEqual(kayitli_kapi.ozetle("defter --sil 3")["sil"], "3")
        self.assertEqual(kayitli_kapi.ozetle("rm -rf /")["komut"], "?")
        self.assertEqual(kayitli_kapi.ozetle("oku 'x")["komut"], "?")
        self.assertEqual(kayitli_kapi.ozetle("gonder --taslak $(id)"), {"komut": "gonder", "bayraklar": ["--taslak"]})


class Sargi(unittest.TestCase):
    def setUp(self):
        self.g = tempfile.TemporaryDirectory()
        d = self.d = self.g.name
        self.kapi = os.path.join(d, "kapi.py")
        with open(self.kapi, "w") as f:
            f.write(SAHTE_KAPI)
        self.kayit = os.path.join(d, "islem.log")

    def tearDown(self):
        self.g.cleanup()

    def calistir(self, satir, girdi="", kapi=None, ek=(), ortam=None, kayit=None):
        kapi_arg = kapi or [self.kapi, "--ayar", "x.json", "--izin", "durum,yaz"]
        return subprocess.run([sys.executable, "-I", SARGI, "--anahtar", "ajan", "--kayit", kayit or self.kayit, *ek, "--",
                               *kapi_arg], input=girdi, capture_output=True, text=True,
                              env=dict(os.environ, SSH_ORIGINAL_COMMAND=satir, **(ortam or {})))

    def kayitlar(self):
        with open(self.kayit, encoding="utf-8") as f:
            return [json.loads(s) for s in f]

    def test_girdi_cikti_ve_kod_aynen_gecer(self):
        r = self.calistir("yaz --baslik konu", girdi="gizli mesaj metni", ortam={"SAHTE_KOD": "3"})
        self.assertEqual(r.returncode, 3)
        self.assertIn("kapı çıktısı: yaz --baslik konu 17 ['--ayar', 'x.json', '--izin', 'durum,yaz']", r.stdout)
        k = self.kayitlar()
        self.assertEqual([x["olay"] for x in k], ["basladi", "bitti"])
        self.assertEqual(k[1]["kod"], 3)
        self.assertEqual(k[1]["anahtar"], "ajan")
        self.assertEqual(k[1]["komut"], "yaz")
        with open(self.kayit, encoding="utf-8") as f:
            ham = f.read()
        self.assertNotIn("gizli", ham)
        self.assertNotIn("konu", ham)
        self.assertEqual(os.stat(self.kayit).st_mode & 0o777, 0o600)

    def test_kayit_acilamazsa_kapi_calismaz(self):
        r = self.calistir("durum", kayit=os.path.join(self.d, "yok", "islem.log"))
        self.assertEqual(r.returncode, 4)
        self.assertNotIn("kapı çıktısı", r.stdout)

    def test_bag_uzerinden_yazmaz(self):
        os.symlink(os.path.join(self.d, "hedef"), self.kayit)
        r = self.calistir("durum")
        self.assertEqual(r.returncode, 4)
        self.assertFalse(os.path.exists(os.path.join(self.d, "hedef")))

    def test_eksik_ayar(self):
        for arg in (["--kayit", self.kayit, "--", self.kapi], ["--anahtar", "a b", "--kayit", self.kayit, "--", self.kapi],
                    ["--anahtar", "ajan", "--", self.kapi], ["--anahtar", "ajan", "--kayit", self.kayit]):
            r = subprocess.run([sys.executable, "-I", SARGI, *arg], capture_output=True, text=True)
            self.assertEqual(r.returncode, 2, arg)

    def test_son(self):
        self.calistir("gonder --taslak 0123abcd")
        self.calistir("durum")
        r = subprocess.run([sys.executable, "-I", SARGI, "--son", "3", "--kayit", self.kayit], capture_output=True, text=True)
        satirlar = r.stdout.splitlines()
        self.assertEqual(len(satirlar), 3)
        self.assertRegex(satirlar[0], r"ajan +bitti +gonder +--taslak taslak=0123abcd +kod=0")
        self.assertRegex(satirlar[1], r"ajan +basladi +durum *$")

    @unittest.skipUnless(os.environ.get("BETIK") and os.path.exists(GERCEK_KAPI), "BETIK ve alt modül gerekli")
    def test_gercek_kapi(self):
        betik = os.path.abspath(os.environ["BETIK"])
        subprocess.run(["git", "init", "-q", "--bare", self.d + "/depo.git"], check=True)
        subprocess.run([sys.executable, "-I", betik, "kur", "--kovan", self.d + "/a", "--ad", "ali", "--adres", self.d + "/depo.git"],
                       check=True, capture_output=True)
        with open(self.d + "/kapi.json", "w") as f:
            json.dump({"betik": betik, "kovan": self.d + "/a"}, f)
        kapi = [os.path.abspath(GERCEK_KAPI), "--ayar", self.d + "/kapi.json", "--izin", "durum,yaz"]
        r = self.calistir("yaz --baslik deneme", girdi="gizli içerik", kapi=kapi)
        self.assertEqual(r.returncode, 0, r.stderr)
        kimlik = re.search(r"^Taslak kimliği: (\w{8})", r.stdout, re.M)[1]
        red = self.calistir(f"gonder --taslak {kimlik}", kapi=kapi)
        self.assertEqual(red.returncode, 3)  # izin yok: kapı reddeder, kayıt reddi de yazar
        son = self.kayitlar()[-1]
        self.assertEqual((son["komut"], son["taslak"], son["kod"]), ("gonder", kimlik, 3))
        self.assertNotIn("gizli", open(self.kayit, encoding="utf-8").read())


if __name__ == "__main__":
    unittest.main(verbosity=2)
