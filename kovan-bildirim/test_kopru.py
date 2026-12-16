#!/usr/bin/env python3
"""kopru.py denemeleri: sahte hm.py ve 127.0.0.1'de geçici bir webhook alıcısı.

  python3 -B -m unittest discover -s kovan-bildirim"""
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest

BURASI = os.path.dirname(os.path.abspath(__file__))
KOPRU = os.path.join(BURASI, "kopru.py")
SAHTE_HM = ("import os, sys\n"
            "open(os.environ['SAHTE_IZ'], 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
            "print(open(os.environ['SAHTE_CIKTI'], encoding='utf-8').read())\n"
            "sys.exit(int(os.environ.get('SAHTE_KOD', '0')))\n")


def hat(okunmamis, numara, gonderen):
    return f"Hat: 40 mesaj, {okunmamis} okunmamış, son {numara}-{gonderen} (başlık: gizli-baslik)\nAnahtar: tamam"


class Kopru(unittest.TestCase):
    def setUp(self):
        self.g = tempfile.TemporaryDirectory()
        d = self.d = self.g.name
        self.hm = os.path.join(d, "hm.py")
        with open(self.hm, "w") as f:
            f.write(SAHTE_HM)
        self.gelen, self.kod_http = [], 200
        test = self

        class Alici(http.server.BaseHTTPRequestHandler):
            def do_POST(s):
                test.gelen.append(json.loads(s.rfile.read(int(s.headers["Content-Length"]))))
                s.send_response(test.kod_http)
                s.end_headers()

            def log_message(s, *a):
                pass
        self.w = http.server.HTTPServer(("127.0.0.1", 0), Alici)
        threading.Thread(target=self.w.serve_forever, daemon=True).start()
        self.ayar = os.path.join(d, "kopru.json")
        self.ayar_yaz({"ben": "daxer", "hm": self.hm, "durum": d + "/durum.json", "dosya": d + "/gelen.bildirim",
                       "webhook": f"http://127.0.0.1:{self.w.server_port}/k", "karsi_dosya": d + "/karsi.bildirim"})

    def tearDown(self):
        self.w.shutdown()
        self.w.server_close()
        self.g.cleanup()

    def ayar_yaz(self, ayar, izin=0o600):
        with open(self.ayar, "w") as f:
            json.dump(ayar, f)
        os.chmod(self.ayar, izin)

    def tur(self, cikti, kod=0, *ek):
        with open(self.d + "/cikti", "w", encoding="utf-8") as f:
            f.write(cikti)
        ortam = dict(os.environ, SAHTE_CIKTI=self.d + "/cikti", SAHTE_KOD=str(kod), SAHTE_IZ=self.d + "/iz")
        return subprocess.run([sys.executable, "-I", KOPRU, "--ayar", self.ayar, *ek], capture_output=True, text=True, env=ortam)

    def oku(self, ad):
        try:
            with open(os.path.join(self.d, ad), encoding="utf-8") as f:
                return f.read().splitlines()
        except OSError:
            return []

    def test_akis(self):
        self.assertEqual(self.tur(hat(1, "0039", "thejasp")).returncode, 0)  # ilk tur: eski mesaj bildirilmez
        self.assertEqual(self.gelen, [])
        self.tur(hat(1, "0039", "thejasp"))  # aynı numara: yine yok
        self.assertEqual(self.gelen, [])
        self.tur(hat(0, "0040", "daxer"))  # biz yazdık: karşı dosyasına
        self.assertEqual(self.gelen, [])
        self.assertEqual(len(self.oku("karsi.bildirim")), 1)
        self.assertIn("daxer yeni mesaj yazdı (0040)", self.oku("karsi.bildirim")[0])
        self.tur(hat(1, "0041", "thejasp"))  # karşıdan yeni mesaj
        self.assertEqual(self.gelen, [{"olay": "yeni_mesaj", "numara": "0041", "gonderen": "thejasp"}])
        self.assertIn("yeni mesaj 0041 (thejasp)", self.oku("gelen.bildirim")[0])
        self.assertEqual(self.oku("iz"), ["durum"] * 4)  # kapıya durum dışında hiçbir şey sorulmadı

    def test_metin_ve_baslik_gitmez(self):
        self.tur(hat(0, "0001", "daxer"))
        self.tur(hat(1, "0002", "thejasp") + "\n| gizli mesaj metni")
        hepsi = json.dumps(self.gelen) + "".join(self.oku("gelen.bildirim"))
        self.assertTrue(self.gelen)
        self.assertNotIn("gizli", hepsi)

    def test_webhook_gidemezse_yeniden_dener(self):
        self.tur(hat(0, "0001", "daxer"))
        self.kod_http = 500
        r = self.tur(hat(1, "0002", "thejasp"))
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("127.0.0.1", r.stderr)  # adres hata metnine sızmaz
        self.kod_http = 200
        self.gelen.clear()
        self.tur(hat(1, "0002", "thejasp"))
        self.assertEqual([g["numara"] for g in self.gelen], ["0002"])

    def test_hata_ve_uyari_bir_kez(self):
        self.tur(hat(0, "0001", "daxer"))
        for _ in range(3):
            self.tur("", kod=255)
        self.assertEqual([g["olay"] for g in self.gelen], ["kapi_hatasi"])
        for _ in range(2):
            self.tur("Uyarı: hatta güvenilemiyor")
        self.assertEqual([g["olay"] for g in self.gelen], ["kapi_hatasi", "kapi_uyarisi"])

    def test_ilk_tur_hata_ise_eski_mesaj_sonra_da_bildirilmez(self):
        self.tur("", kod=255)
        self.gelen.clear()
        self.tur(hat(1, "0039", "thejasp"))
        self.assertEqual(self.gelen, [])

    def test_ayar_denetimi(self):
        self.ayar_yaz({"ben": "daxer", "webhook": "http://127.0.0.1:1/x"}, izin=0o644)
        self.assertIn("chmod 600", self.tur(hat(0, "1", "a")).stderr)
        self.ayar_yaz({"ben": "daxer"})
        self.assertIn("en az bir hedef", self.tur(hat(0, "1", "a")).stderr)
        self.ayar_yaz({"dosya": "x"})
        self.assertIn("'ben'", self.tur(hat(0, "1", "a")).stderr)

    def test_dene(self):
        self.assertEqual(self.tur("", 0, "--dene").returncode, 0)
        self.assertEqual([g["olay"] for g in self.gelen], ["yeni_mesaj"])  # karşı tarafa webhook yok, dosya var
        self.assertEqual(len(self.oku("karsi.bildirim")), 1)
        self.assertEqual(self.oku("iz"), [])  # --dene kapıya sormaz


if __name__ == "__main__":
    unittest.main(verbosity=2)
