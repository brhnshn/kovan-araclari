#!/usr/bin/env python3
"""doktor.py denemeleri: geçici dizinlerde sahte kurulum, geçici SSH anahtarları ve sahte hm.py. root gerekmez.

  python3 -B -m unittest discover -s kovan-doktor"""
import contextlib
import getpass
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

BURASI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BURASI)
sys.dont_write_bytecode = True
import doktor  # noqa: E402

BEN = getpass.getuser()


def anahtar(d, ad, parola=""):
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", parola, "-C", ad, "-f", os.path.join(d, ad)], check=True)
    with open(os.path.join(d, ad + ".pub")) as f:
        return f.read().strip()


def calistir(*arg):
    cikti = io.StringIO()
    with contextlib.redirect_stdout(cikti):
        kod = doktor.main(list(arg))
    return kod, cikti.getvalue()


class Cozumleme(unittest.TestCase):
    def test_satir(self):
        s = doktor.satir_coz('restrict,command="/usr/bin/python3 -I /opt/k/kapi.py --ayar /h/k.json --izin durum,yaz --ajan" '
                             'ssh-ed25519 AAAAC3 ajan anahtarı')
        self.assertTrue(s["secenekler"]["restrict"])
        self.assertEqual(s["tur"], "ssh-ed25519")
        self.assertEqual(s["yorum"], "ajan anahtarı")
        k = doktor.komut_coz(s["secenekler"]["command"])
        self.assertEqual((k["kapi"], k["ajan"], k["izin"], k["ayar"]), (True, True, "durum,yaz", "/h/k.json"))
        self.assertEqual(doktor.satir_coz("ssh-ed25519 AAAAC3 duz")["secenekler"], {})
        self.assertIsNone(doktor.satir_coz("# yorum"))
        self.assertTrue(doktor.satir_coz("bozuk")["bozuk"])

    def test_varsayilan_izin_ve_sargi(self):
        k = doktor.komut_coz("/usr/bin/python3 -I /opt/a/kovan-kayit/kayitli_kapi.py --anahtar bot --syslog -- /opt/h/kapi.py --ayar x")
        self.assertEqual((k["kapi"], k["kayitli"], k["izin"]), (True, True, "durum,oku,yaz"))

    def test_adres(self):
        bir = {doktor.adres_normal(a) for a in ("git@github.com:x/kovan.git", "https://github.com/x/kovan",
                                                "ssh://git@github.com/x/kovan.git", "https://github.com/X/kovan.git/")}
        self.assertEqual(bir, {"github.com/x/kovan"})
        self.assertNotEqual(doktor.adres_normal("git@github.com:x/kovan-2.git"), "github.com/x/kovan")


class Sunucu(unittest.TestCase):
    def setUp(self):
        self.g = tempfile.TemporaryDirectory()
        d = self.d = self.g.name
        os.makedirs(d + "/kapi")
        for b in ("kapi.py", "hm.py", "hivemind.py"):
            with open(f"{d}/kapi/{b}", "w") as f:
                f.write("# sahte\n")
            os.chmod(f"{d}/kapi/{b}", 0o644)
        os.chmod(d + "/kapi", 0o755)
        subprocess.run(["git", "init", "-q", "--bare", d + "/kovan"], check=True)
        subprocess.run(["git", "-C", d + "/kovan", "remote", "add", "origin", "git@github.com:x/kovan.git"], check=True)
        self.ayar({"betik": d + "/kapi/hivemind.py", "kovan": d + "/kovan", "ajan_gonderebilir": True})
        os.makedirs(d + "/ssh", mode=0o700)
        kapi = f"/usr/bin/python3 -I {d}/kapi/kapi.py --ayar {d}/kapi.json"
        self.yetkili([f'restrict,command="{kapi} --izin durum,oku,yaz --ajan" {anahtar(d, "ajan")}',
                      f'restrict,command="{kapi} --izin gonder" {anahtar(d, "onay", "parola123")}'])

    def tearDown(self):
        self.g.cleanup()

    def ayar(self, veri, izin=0o600):
        with open(self.d + "/kapi.json", "w") as f:
            json.dump(veri, f)
        os.chmod(self.d + "/kapi.json", izin)

    def yetkili(self, satirlar, izin=0o600):
        with open(self.d + "/ssh/authorized_keys", "w") as f:
            f.write("\n".join(satirlar) + "\n")
        os.chmod(self.d + "/ssh/authorized_keys", izin)

    def calistir(self, *ek):
        d = self.d
        return calistir("sunucu", "--kullanici", BEN, "--kapi-sahibi", BEN, "--kapi-dizini", d + "/kapi", "--ayar", d + "/kapi.json",
                        "--yetkili", d + "/ssh/authorized_keys", "--ara", d, *ek)

    def satirlar(self, cikti, seviye):
        return [s for s in cikti.splitlines() if s.startswith(f"[{seviye}")]

    def test_saglikli_kurulumun_kapi_kisimlari(self):
        _, cikti = self.calistir()
        self.assertIn("ajan gönderimi AÇIK", cikti)
        self.assertRegex(cikti, r"satır 1 \(ajan, SHA256:\S+\): izin=durum,gonder,oku,yaz; ajan anahtarı, gönderim AÇIK")
        self.assertRegex(cikti, r"satır 2 \(onay, SHA256:\S+\): izin=gonder; gönderim anahtarı")
        self.assertIn("kovan klonu: " + self.d + "/kovan → git@github.com:x/kovan.git", cikti)
        self.assertIn("başka canlı klon yok", cikti)
        hatalar = [s for s in self.satirlar(cikti, "HATA") if "kullanıcı:" not in s]  # test kullanıcısı sudo grubunda olabilir
        self.assertEqual(hatalar, [])

    def test_ajan_kapaliyken_gonderemez(self):
        self.ayar({"betik": self.d + "/kapi/hivemind.py", "kovan": self.d + "/kovan", "ajan_gonderebilir": "true"})
        _, cikti = self.calistir()
        self.assertIn('ajan_gonderebilir = "true"; yalnız JSON true açar', cikti)
        self.assertRegex(cikti, r"satır 1 [^\n]*izin=durum,oku,yaz; ajan anahtarı, gönderim kapalı")

    def test_kisitsiz_ve_bozuk_satirlar(self):
        self.yetkili([anahtar(self.d, "kabuk"),
                      f'command="/usr/bin/python3 /x/kapi.py --izin durum,servis" {anahtar(self.d, "servis")}',
                      'restrict,command="/bin/bash" ' + anahtar(self.d, "bash")])
        kod, cikti = self.calistir()
        self.assertEqual(kod, 2)
        self.assertRegex(cikti, r"HATA.*satır 1 \(kabuk.*zorunlu komut yok")
        self.assertRegex(cikti, r"UYARI.*satır 2 .*'restrict' yok")
        self.assertRegex(cikti, r"HATA.*satır 2 .*tanımadığı komut var \(servis\)")
        self.assertRegex(cikti, r"UYARI.*satır 3 .*kapi.py değil")

    def test_izin_ve_sahiplik(self):
        os.chmod(self.d + "/kapi/kapi.py", 0o666)
        self.ayar({"betik": self.d + "/kapi/hivemind.py", "kovan": self.d + "/kovan"}, izin=0o666)
        with open(self.d + "/ssh/authorized_keys") as f:
            self.yetkili(f.read().splitlines(), izin=0o666)
        kod, cikti = self.calistir()
        self.assertEqual(kod, 2)
        self.assertRegex(cikti, r"HATA.*kapı dosyaları: .*kapi.py grup ya da herkes yazabiliyor")
        self.assertRegex(cikti, r"HATA.*kapi.json: grup ya da herkes yazabiliyor")
        self.assertRegex(cikti, r"HATA.*authorized_keys: grup ya da herkes yazabiliyor")

    def test_eksikler(self):
        os.remove(self.d + "/kapi.json")
        kod, cikti = calistir("sunucu", "--kullanici", "boyle-bir-kullanici-yok", "--kapi-sahibi", BEN,
                              "--kapi-dizini", self.d + "/yok", "--ayar", self.d + "/kapi.json",
                              "--yetkili", self.d + "/yok/authorized_keys", "--ara")
        self.assertEqual(kod, 2)
        for beklenen in ("kullanıcısı yok", "kapi.json yok", "/yok yok", "authorized_keys yok"):
            self.assertIn(beklenen, cikti)

    def test_ikinci_klon(self):
        subprocess.run(["git", "init", "-q", self.d + "/ev/yedek"], check=True)
        subprocess.run(["git", "-C", self.d + "/ev/yedek", "remote", "add", "origin", "https://github.com/x/kovan.git"], check=True)
        subprocess.run(["git", "init", "-q", "--bare", self.d + "/ev/baska"], check=True)
        subprocess.run(["git", "-C", self.d + "/ev/baska", "remote", "add", "origin", "https://github.com/x/kovan-baska.git"], check=True)
        kod, cikti = self.calistir()
        self.assertRegex(cikti, r"UYARI.*ikinci klon: .*/ev/yedek aynı depoyu")
        self.assertNotIn("/ev/baska", cikti)

    def test_bildirim_ayari(self):
        with open(self.d + "/bildir.json", "w") as f:
            f.write("{}")
        os.chmod(self.d + "/bildir.json", 0o644)
        _, cikti = self.calistir("--bildirim-ayar", self.d + "/bildir.json")
        self.assertRegex(cikti, r"HATA.*bildirim: .*600 olmalı")


class Istemci(unittest.TestCase):
    def setUp(self):
        self.g = tempfile.TemporaryDirectory()
        d = self.d = self.g.name
        anahtar(d, "ajan")
        anahtar(d, "parolali", "parola123")
        anahtar(d, "parolasiz")
        self.config = d + "/config"
        with open(self.config, "w") as f:
            for ad, dosya in (("kapi", "ajan"), ("onay", "parolali"), ("kotu-onay", "parolasiz")):
                f.write(f"Host {ad}\n  HostName 127.0.0.1\n  Port 2222\n  User kovan\n  IdentityFile {d}/{dosya}\n"
                        f"  IdentitiesOnly yes\n  UserKnownHostsFile {d}/known_hosts\n")
        self.hm = d + "/hm.py"
        self.hm_yaz("print('Hat: 40 mesaj, 1 okunmamış, son 0040-thejasp')")

    def tearDown(self):
        self.g.cleanup()

    def hm_yaz(self, govde):
        with open(self.hm, "w") as f:
            f.write("import os, sys\nassert sys.argv[1:] == ['durum'] and os.environ['HM_SUNUCU'] == 'kapi'\n" + govde + "\n")

    def calistir(self, *ek):
        return calistir("istemci", "--hm", self.hm, "--sunucu", "kapi", "--ssh-config", self.config, *ek)

    def test_saglikli(self):
        kod, cikti = self.calistir("--gonder-sunucu", "onay")
        self.assertIn("kapi → kovan@127.0.0.1:2222", cikti)
        self.assertIn("[TAMAM] hm.py durum: Hat: 40 mesaj", cikti)
        self.assertIn(f"{self.d}/parolali parolalı", cikti)
        self.assertIn("[127.0.0.1]:2222 known_hosts'ta yok", cikti)
        self.assertEqual(kod, 1)  # yalnız known_hosts uyarısı

    def test_parolasiz_gonderim_anahtari(self):
        kod, cikti = self.calistir("--gonder-sunucu", "kotu-onay")
        self.assertEqual(kod, 2)
        self.assertIn("PAROLASIZ", cikti)

    def test_baglanti_hatasi_ipucu(self):
        self.hm_yaz("sys.stderr.write('ssh: connect to host 127.0.0.1 port 2222: Connection refused\\n'); sys.exit(255)")
        kod, cikti = self.calistir()
        self.assertEqual(kod, 2)
        self.assertIn("port 2222 doğru mu", cikti)

    def test_anahtar_izni(self):
        os.chmod(self.d + "/ajan", 0o644)
        _, cikti = self.calistir()
        self.assertRegex(cikti, r"HATA.*ajan izni 0o644")


if __name__ == "__main__":
    unittest.main(verbosity=2)
