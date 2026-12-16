#!/usr/bin/env python3
"""Kovan kurulum ve sağlık denetimi. Yalnız okur: dosya, izin, ayar ve anahtar değiştirmez, mesaj okumaz ve göndermez.

  sudo python3 -I doktor.py sunucu [--kullanici kovan] [--kapi-dizini /opt/hivemind-kapi] [--ayar YOL] [--yetkili YOL]
                                   [--bildirim-ayar YOL] [--zamanlayici hivemind-bildir.timer] [--ara /home] [--ag]
  python3 -I doktor.py istemci [--hm /opt/hivemind-kapi/hm.py] [--sunucu AD] [--gonder-sunucu AD] [--zamanlayici AD]

Sunucu: kapı kullanıcısı, kapı dosyalarının sahipliği ve izinleri, kapi.json, authorized_keys satırlarındaki izinler
(--ajan dahil) ve parmak izleri, kovan klonu, ikinci canlı klon, bildirim. --ag ile kovan kullanıcısının deposuna
yazabildiği (deploy key salt okunur mu) da denenir; bu, uzak depoya bağlanır ama hiçbir şey göndermez (push --dry-run).
İstemci: SSH adının çözümü (sunucu, port, anahtar), known_hosts, `hm.py durum`, parolalı gönderim anahtarının gerçekten
parolalı olduğu. Çıkış kodu: 0 sorun yok, 1 uyarı var, 2 hata var."""
import argparse
import json
import os
import pwd
import grp
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile

KOMUTLAR = {"durum", "oku", "yaz", "gonder", "defter"}
YETKILI_GRUPLAR = {"sudo", "wheel", "admin", "adm", "docker", "lxd", "libvirt", "disk"}
SEVIYE = {"TAMAM": 0, "BILGI": 0, "UYARI": 1, "HATA": 2}


class Rapor:
    def __init__(self):
        self.satirlar = []

    def ekle(self, seviye, konu, metin):
        self.satirlar.append((seviye, konu, metin))
        print(f"[{seviye:<5}] {konu}: {metin}", flush=True)

    def kod(self):
        return max([SEVIYE[s] for s, _, _ in self.satirlar] or [0])


def kos(komut, **k):
    k.setdefault("timeout", 60)
    try:
        return subprocess.run(komut, capture_output=True, text=True, stdin=subprocess.DEVNULL, **k)
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(komut, 255, "", f"{type(e).__name__}: {e}")


def ad_uid(ad):
    try:
        return pwd.getpwnam(ad).pw_uid
    except KeyError:
        return None


def sahip_adi(uid):
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


def yazilabilir_mi(st):
    return bool(st.st_mode & (stat.S_IWGRP | stat.S_IWOTH))


# ---- authorized_keys ----

def satir_coz(satir):
    """authorized_keys satırını (seçenekler, anahtar türü, anahtar, yorum) olarak ayırır; tırnak içindeki boşluğu korur."""
    satir = satir.strip()
    if not satir or satir.startswith("#"):
        return None
    secenek, i, tirnak = "", 0, False
    if not re.match(r"(ssh-|ecdsa-|sk-)", satir):
        while i < len(satir):
            c = satir[i]
            if c == '"' and (i == 0 or satir[i - 1] != "\\"):
                tirnak = not tirnak
            elif c in " \t" and not tirnak:
                break
            i += 1
        secenek, satir = satir[:i], satir[i:].strip()
    parca = satir.split(None, 2)
    if len(parca) < 2:
        return {"bozuk": True}
    secenekler = {}
    for s in re.findall(r'(?:[^,"]|"(?:\\.|[^"\\])*")+', secenek):
        ad, _, deger = s.partition("=")
        secenekler[ad.lower()] = deger[1:-1].replace('\\"', '"') if deger.startswith('"') else (deger or True)
    return {"secenekler": secenekler, "tur": parca[0], "anahtar": parca[1], "yorum": parca[2] if len(parca) > 2 else ""}


def komut_coz(komut):
    """Zorunlu komuttan kapı ayrıntılarını çıkarır: betik, --ayar, --izin, --ajan, kayıt sargısı."""
    try:
        p = shlex.split(komut)
    except ValueError:
        return None
    betikler = [x for x in p if x.endswith(".py")]
    sonuc = {"kapi": any(os.path.basename(x) == "kapi.py" for x in betikler),
             "kayitli": any(os.path.basename(x) == "kayitli_kapi.py" for x in betikler),
             "betikler": betikler, "ajan": "--ajan" in p, "ayar": None, "izin": None}
    for i, x in enumerate(p):
        for ad in ("ayar", "izin"):
            if x == f"--{ad}" and i + 1 < len(p):
                sonuc[ad] = p[i + 1]
            elif x.startswith(f"--{ad}="):
                sonuc[ad] = x.split("=", 1)[1]
    if sonuc["kapi"] and sonuc["izin"] is None:
        sonuc["izin"] = "durum,oku,yaz"  # kapi.py varsayılanı
    return sonuc


def parmak_izi(tur, anahtar):
    with tempfile.NamedTemporaryFile("w", suffix=".pub") as f:
        f.write(f"{tur} {anahtar}\n")
        f.flush()
        r = kos(["ssh-keygen", "-lf", f.name])
    return r.stdout.split()[1] if r.returncode == 0 and len(r.stdout.split()) > 1 else None


def yetkili_denetle(rapor, yol, kovan_uid, ayar_yolu, ajan_acik, sahip_uid=0):
    konu = "authorized_keys"
    try:
        st = os.stat(yol)
        with open(yol, encoding="utf-8") as f:
            satirlar = f.read().splitlines()
    except PermissionError:
        rapor.ekle("UYARI", konu, f"{yol} okunamadı; tam denetim için root ile çalıştır")
        return
    except OSError:
        rapor.ekle("HATA", konu, f"{yol} yok")
        return
    if kovan_uid is not None and st.st_uid not in (kovan_uid, 0):
        rapor.ekle("HATA", konu, f"sahibi {sahip_adi(st.st_uid)}; kapı kullanıcısı ya da root olmalı")
    if yazilabilir_mi(st):
        rapor.ekle("HATA", konu, f"grup ya da herkes yazabiliyor ({oct(st.st_mode & 0o777)}); sshd reddedebilir, başkası anahtar ekleyebilir")
    ssh_dizin = os.stat(os.path.dirname(yol))
    if ssh_dizin.st_mode & 0o077:
        rapor.ekle("UYARI", konu, f".ssh dizini {oct(ssh_dizin.st_mode & 0o777)}; 700 olmalı")
    sayac = {"gonder": 0, "ajan_gonder": 0}
    for no, ham in enumerate(satirlar, 1):
        s = satir_coz(ham)
        if s is None:
            continue
        ad = f"satır {no}"
        if s.get("bozuk"):
            rapor.ekle("HATA", konu, f"{ad}: çözülemedi")
            continue
        iz = parmak_izi(s["tur"], s["anahtar"]) or "parmak izi alınamadı"
        etiket = f"{ad} ({s['yorum'] or 'yorumsuz'}, {iz})"
        sec = s["secenekler"]
        if "command" not in sec:
            rapor.ekle("HATA", konu, f"{etiket}: zorunlu komut yok; bu anahtar kapıyı atlayıp kabuk açar")
            continue
        if "restrict" not in sec:
            rapor.ekle("UYARI", konu, f"{etiket}: 'restrict' yok (port yönlendirme, pty ve ajan iletimi açık kalabilir)")
        k = komut_coz(sec["command"])
        if not k or not k["kapi"]:
            rapor.ekle("UYARI", konu, f"{etiket}: zorunlu komut kapi.py değil: {sec['command'][:80]}")
            continue
        izin = set(filter(None, (k["izin"] or "").split(",")))
        if izin - KOMUTLAR:
            rapor.ekle("HATA", konu, f"{etiket}: --izin içinde kapının tanımadığı komut var ({','.join(sorted(izin - KOMUTLAR))}); kapı bu anahtarı hep reddeder")
            continue
        if ayar_yolu and k["ayar"] and os.path.realpath(k["ayar"]) != os.path.realpath(ayar_yolu):
            rapor.ekle("UYARI", konu, f"{etiket}: başka ayar dosyası kullanıyor ({k['ayar']})")
        etkin = set(izin)
        notlar = []
        if k["ajan"]:
            etkin.discard("gonder")
            if ajan_acik:
                etkin.add("gonder")
            notlar.append("ajan anahtarı, gönderim " + ("AÇIK (kapi.json)" if ajan_acik else "kapalı"))
        if k["kayitli"]:
            notlar.append("işlem kaydı açık")
        for b in k["betikler"]:
            try:
                bst = os.stat(b)
                if bst.st_uid != sahip_uid or yazilabilir_mi(bst):
                    rapor.ekle("HATA", konu, f"{etiket}: {b} {sahip_adi(sahip_uid)} sahipliğinde değil ya da başkası yazabiliyor")
            except OSError:
                rapor.ekle("HATA", konu, f"{etiket}: {b} bulunamadı")
        if "gonder" in etkin:
            sayac["gonder"] += 1
            if k["ajan"]:
                sayac["ajan_gonder"] += 1
            else:
                notlar.append("gönderim anahtarı: parolalı olmalı, bunu istemci tarafında 'doktor.py istemci --gonder-sunucu' denetler")
        rapor.ekle("BILGI", konu, f"{etiket}: izin={','.join(sorted(etkin)) or '-'}" + ("; " + "; ".join(notlar) if notlar else ""))
    if not sayac["gonder"]:
        rapor.ekle("BILGI", konu, "hiçbir anahtar gönderemiyor (yalnız taslak açılır)")


# ---- sunucu ----

def kullanici_denetle(rapor, ad):
    konu = "kullanıcı"
    try:
        p = pwd.getpwnam(ad)
    except KeyError:
        rapor.ekle("HATA", konu, f"'{ad}' kullanıcısı yok")
        return None
    if p.pw_uid == 0:
        rapor.ekle("HATA", konu, f"'{ad}' root; kovan ayrı ve yetkisiz bir kullanıcıda durmalı")
    if os.path.basename(p.pw_shell) in ("nologin", "false"):
        rapor.ekle("HATA", konu, f"kabuğu {p.pw_shell}; sshd zorunlu komutu kabukla başlatır, kapı hiç çalışmaz (/bin/sh kullan)")
    gruplar = {g.gr_name for g in grp.getgrall() if ad in g.gr_mem} | {grp.getgrgid(p.pw_gid).gr_name}
    if gruplar & YETKILI_GRUPLAR:
        rapor.ekle("HATA", konu, f"yetkili gruplarda: {', '.join(sorted(gruplar & YETKILI_GRUPLAR))}")
    try:
        ev = os.stat(p.pw_dir)
        if ev.st_mode & 0o077:
            rapor.ekle("UYARI", konu, f"ev dizini {oct(ev.st_mode & 0o777)}; 700 olmalı (kovan anahtarlığı orada)")
    except OSError:
        rapor.ekle("HATA", konu, f"ev dizini yok: {p.pw_dir}")
    rapor.ekle("TAMAM", konu, f"{ad} (uid {p.pw_uid}, kabuk {p.pw_shell})")
    return p


def kapi_dizini_denetle(rapor, dizin, sahip_uid, kovan_uid, betik):
    konu = "kapı dosyaları"
    try:
        st = os.stat(dizin)
    except OSError:
        rapor.ekle("HATA", konu, f"{dizin} yok")
        return
    sorun = False
    for yol in [dizin] + [os.path.join(dizin, d) for d in ("kapi.py", "hm.py")] + ([betik] if betik else []):
        try:
            s = os.stat(yol)
        except OSError:
            if yol.endswith("kapi.py") or yol == betik:
                rapor.ekle("HATA", konu, f"{yol} yok")
                sorun = True
            continue
        if s.st_uid != sahip_uid:
            rapor.ekle("HATA", konu, f"{yol} sahibi {sahip_adi(s.st_uid)}; {sahip_adi(sahip_uid)} olmalı")
            sorun = True
        if yazilabilir_mi(s):
            rapor.ekle("HATA", konu, f"{yol} grup ya da herkes yazabiliyor ({oct(s.st_mode & 0o777)})")
            sorun = True
        if kovan_uid is not None and s.st_uid == kovan_uid and kovan_uid != sahip_uid:
            rapor.ekle("HATA", konu, f"{yol} kapı kullanıcısına ait; kapıyı kendisi değiştirebilir")
            sorun = True
    if not sorun:
        rapor.ekle("TAMAM", konu, f"{dizin} ve betikler {sahip_adi(st.st_uid)} sahipliğinde, başkası yazamıyor")


def ayar_denetle(rapor, yol, kovan_uid):
    konu = "kapi.json"
    try:
        st = os.stat(yol)
        with open(yol, encoding="utf-8") as f:
            ayar = json.load(f)
    except PermissionError:
        rapor.ekle("UYARI", konu, f"{yol} okunamadı; tam denetim için root ile çalıştır")
        return None
    except FileNotFoundError:
        rapor.ekle("HATA", konu, f"{yol} yok")
        return None
    except (OSError, ValueError) as e:
        rapor.ekle("HATA", konu, f"{yol} okunamadı ya da JSON değil ({type(e).__name__})")
        return None
    if not isinstance(ayar, dict) or not ayar.get("betik") or not ayar.get("kovan"):
        rapor.ekle("HATA", konu, "'betik' ve 'kovan' alanları gerekli")
        return None
    if yazilabilir_mi(st):
        rapor.ekle("HATA", konu, f"grup ya da herkes yazabiliyor ({oct(st.st_mode & 0o777)}); ajan gönderim ayarını açabilir")
    if st.st_uid not in (0, kovan_uid):
        rapor.ekle("UYARI", konu, f"sahibi {sahip_adi(st.st_uid)}; root ya da kapı kullanıcısı olmalı, ajan bu dosyayı yazamamalı")
    deger = ayar.get("ajan_gonderebilir")
    if deger is not None and not isinstance(deger, bool):
        rapor.ekle("UYARI", konu, f"ajan_gonderebilir = {json.dumps(deger)}; yalnız JSON true açar, bu değer kapalı sayılır")
    rapor.ekle("TAMAM", konu, f"betik {ayar['betik']}, kovan {ayar['kovan']}, ajan gönderimi "
               + ("AÇIK" if deger is True else "kapalı"))
    return ayar


def kovan_kullanicisi_olarak(kullanici, komut):
    """Komutu kovan kullanıcısının kimliğiyle çalıştırır (root ise); kendisi zaten oysa doğrudan."""
    if pwd.getpwuid(os.geteuid()).pw_name == kullanici:
        return komut
    if os.geteuid() == 0 and shutil.which("runuser"):
        return ["runuser", "-u", kullanici, "--", *komut]
    return None


def klon_denetle(rapor, kovan, kullanici, ag):
    konu = "kovan klonu"
    git = ["git", "-c", "safe.directory=*", "-C", kovan]
    r = kos(git + ["remote", "get-url", "--push", "origin"])
    if r.returncode:
        rapor.ekle("HATA" if os.path.isdir(kovan) else "UYARI", konu,
                   f"{kovan} içinde origin okunamadı" + ("" if os.access(kovan, os.R_OK) else " (izin yok; root ile çalıştır)"))
        return None
    adres = r.stdout.strip()
    rapor.ekle("TAMAM", konu, f"{kovan} → {adres}")
    if ag:
        ref = kos(git + ["for-each-ref", "--count=1", "--format=%(objectname)"]).stdout.strip()
        kaynak = ref or "HEAD"  # kovan çoğunlukla çalışma ağacısız: HEAD çözülmeyebilir, var olan bir ref kullanılır
        komut = kovan_kullanicisi_olarak(kullanici, git + ["push", "--dry-run", "--porcelain", "origin",
                                                         f"{kaynak}:refs/heads/kapi-doktor-deneme"])
        if komut is None:
            rapor.ekle("UYARI", "depo yazma", f"denemek için root ya da {kullanici} olarak çalıştır")
        else:
            y = kos(komut, timeout=60, env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
            hata = (y.stderr + y.stdout).lower()
            if y.returncode == 0:
                rapor.ekle("TAMAM", "depo yazma", "kovan kullanıcısı depoya yazabiliyor (dry-run, hiçbir şey gönderilmedi)")
            elif "read only" in hata or "read-only" in hata or "write access" in hata or "403" in hata:
                rapor.ekle("HATA", "depo yazma", "anahtar salt okunur (deploy key'e 'Allow write access' ver)")
            else:
                rapor.ekle("HATA", "depo yazma", "denenemedi: " + (y.stderr.strip().splitlines() or ["bilinmeyen hata"])[-1][:160])
    return adres


def adres_normal(adres):
    """git@github.com:a/b.git, https://github.com/a/b, ssh://git@github.com/a/b.git → github.com/a/b"""
    a = re.sub(r"^[a-z+]+://", "", adres.strip())
    a = re.sub(r"^[^@/]+@", "", a)
    a = re.sub(r"^([^/:]+):(?!\d+/)", r"\1/", a)  # scp biçimi; ssh://host:port/ portu korunur
    return re.sub(r"(\.git)?/*$", "", a).lower()


def ikinci_klon_ara(rapor, kokler, adres, kovan, derinlik=4):
    konu = "ikinci klon"
    hedef = os.path.realpath(kovan)
    aranan = adres_normal(adres)
    bulunan = []
    for kok in kokler:
        for dizin, alt, dosyalar in os.walk(kok, onerror=lambda e: None):
            if dizin[len(kok):].count(os.sep) >= derinlik:
                alt[:] = []
            alt[:] = [a for a in alt if a not in ("node_modules", ".cache", "proc", ".local")]
            config = None
            if ".git" in alt:
                config = os.path.join(dizin, ".git", "config")
                alt.remove(".git")
            elif "config" in dosyalar and "HEAD" in dosyalar and "objects" in alt:
                config = os.path.join(dizin, "config")
            if not config:
                continue
            try:
                with open(config, encoding="utf-8", errors="replace") as f:
                    icerik = f.read()
            except OSError:
                continue
            adresler = {adres_normal(u) for u in re.findall(r"^\s*(?:push)?url\s*=\s*(\S+)", icerik, re.M)}
            if aranan in adresler and os.path.realpath(dizin) != hedef:
                bulunan.append(dizin)
    for d in bulunan:
        rapor.ekle("UYARI", konu, f"{d} aynı depoyu gösteriyor; yedekse açma, canlıysa iki kopya aynı anda yazar")
    if not bulunan:
        rapor.ekle("TAMAM", konu, f"{', '.join(kokler)} altında başka canlı klon yok (okunabilen dizinlerde)")


def bildirim_denetle(rapor, ayar_yolu, kovan_uid, zamanlayici, kullanici_servisi=False):
    if ayar_yolu:
        try:
            st = os.stat(ayar_yolu)
            if st.st_mode & 0o077:
                rapor.ekle("HATA", "bildirim", f"{ayar_yolu} {oct(st.st_mode & 0o777)}; bot anahtarı taşır, 600 olmalı")
            elif kovan_uid is not None and st.st_uid != kovan_uid:
                rapor.ekle("UYARI", "bildirim", f"{ayar_yolu} sahibi {sahip_adi(st.st_uid)}")
            else:
                rapor.ekle("TAMAM", "bildirim", f"{ayar_yolu} yalnız sahibine açık")
        except OSError:
            rapor.ekle("HATA", "bildirim", f"{ayar_yolu} yok")
    if zamanlayici and shutil.which("systemctl"):
        r = kos(["systemctl", *(["--user"] if kullanici_servisi else []), "is-active", zamanlayici])
        durum = r.stdout.strip() or "bilinmiyor"
        rapor.ekle("TAMAM" if durum == "active" else "UYARI", "bildirim", f"{zamanlayici}: {durum}")


def sunucu(a):
    rapor = Rapor()
    p = kullanici_denetle(rapor, a.kullanici)
    kovan_uid = p.pw_uid if p else None
    ev = p.pw_dir if p else f"/home/{a.kullanici}"
    ayar_yolu = a.ayar or os.path.join(ev, "kapi.json")
    ayar = ayar_denetle(rapor, ayar_yolu, kovan_uid)
    sahip = ad_uid(a.kapi_sahibi)
    if sahip is None:
        rapor.ekle("HATA", "kapı dosyaları", f"'{a.kapi_sahibi}' kullanıcısı yok")
    else:
        kapi_dizini_denetle(rapor, a.kapi_dizini, sahip, kovan_uid, ayar and ayar.get("betik"))
    yetkili_denetle(rapor, a.yetkili or os.path.join(ev, ".ssh", "authorized_keys"), kovan_uid, ayar_yolu,
                    bool(ayar and ayar.get("ajan_gonderebilir") is True), sahip if sahip is not None else 0)
    if ayar:
        adres = klon_denetle(rapor, ayar["kovan"], a.kullanici, a.ag)
        if adres and a.ara:
            ikinci_klon_ara(rapor, a.ara, adres, ayar["kovan"])
    bildirim_denetle(rapor, a.bildirim_ayar, kovan_uid, a.zamanlayici)
    return ozet(rapor)


# ---- istemci ----

def ssh_ayari(ad, ssh_config=None):
    r = kos(["ssh", *(["-F", ssh_config] if ssh_config else []), "-G", ad])
    if r.returncode:
        return None
    ayar = {}
    for s in r.stdout.splitlines():
        k, _, v = s.partition(" ")
        ayar.setdefault(k, []).append(v)
    return ayar


def anahtar_dosyalari(ayar):
    return [os.path.expanduser(y) for y in ayar.get("identityfile", []) if os.path.exists(os.path.expanduser(y))]


def ssh_adi_denetle(rapor, konu, ad, ssh_config):
    ayar = ssh_ayari(ad, ssh_config)
    if not ayar:
        rapor.ekle("HATA", konu, f"'{ad}' SSH ayarı çözülemedi")
        return None
    host, port, user = ayar.get("hostname", ["?"])[0], ayar.get("port", ["22"])[0], ayar.get("user", ["?"])[0]
    rapor.ekle("BILGI", konu, f"{ad} → {user}@{host}:{port}")
    dosyalar = anahtar_dosyalari(ayar)
    if not dosyalar:
        rapor.ekle("HATA", konu, f"'{ad}' için anahtar dosyası bulunamadı (IdentityFile)")
    for d in dosyalar:
        m = os.stat(d).st_mode & 0o777
        if m & 0o077:
            rapor.ekle("HATA", konu, f"{d} izni {oct(m)}; ssh reddeder, 600 olmalı")
    if ayar.get("identitiesonly", ["no"])[0] != "yes":
        rapor.ekle("UYARI", konu, f"'{ad}' için IdentitiesOnly yes değil; ssh ajanındaki başka bir anahtar (ör. daha yetkili olan) denenebilir")
    bilinen = host if port == "22" else f"[{host}]:{port}"
    kh = ayar.get("userknownhostsfile", ["~/.ssh/known_hosts"])[0].split()
    if not any(kos(["ssh-keygen", "-F", bilinen, "-f", os.path.expanduser(f)]).returncode == 0 for f in kh):
        rapor.ekle("UYARI", konu, f"{bilinen} known_hosts'ta yok; ilk bağlantıda parmak izini sunucudan doğrula")
    return ayar, dosyalar


def istemci(a):
    rapor = Rapor()
    if not os.path.exists(a.hm):
        rapor.ekle("HATA", "istemci", f"{a.hm} yok")
        return ozet(rapor)
    ad = a.sunucu or os.environ.get("HM_SUNUCU")
    if not ad:
        try:
            with open(os.path.expanduser("~/.config/hm.json"), encoding="utf-8") as f:
                ad = json.load(f)["sunucu"]
        except (OSError, ValueError, KeyError):
            rapor.ekle("HATA", "istemci", "sunucu adı yok (HM_SUNUCU ya da ~/.config/hm.json)")
    if ad:
        sonuc = ssh_adi_denetle(rapor, "kapı bağlantısı", ad, a.ssh_config)
        ortam = dict(os.environ, HM_SUNUCU=ad)
        if a.ssh_config:
            ortam["HM_SSH"] = f"ssh -F {a.ssh_config}"
        r = kos([sys.executable, "-I", a.hm, "durum"], env=ortam, timeout=120)
        if r.returncode == 0:
            hat = next((s for s in r.stdout.splitlines() if s.startswith("Hat:")), "çıktıda Hat satırı yok")
            rapor.ekle("TAMAM" if "Uyarı" not in r.stdout else "UYARI", "hm.py durum", hat)
        else:
            hata = (r.stderr.strip().splitlines() or ["bilinmeyen hata"])[-1][:200]
            ipucu = ""
            if "refused" in hata.lower() and sonuc:
                ipucu = f" (port {sonuc[0].get('port', ['?'])[0]} doğru mu? sshd bu portta dinliyor mu?)"
            elif "permission denied" in hata.lower():
                ipucu = " (anahtar authorized_keys'te yok ya da yanlış kullanıcı)"
            elif "host key verification" in hata.lower():
                ipucu = " (known_hosts'ta yok ya da sunucu anahtarı değişmiş)"
            rapor.ekle("HATA", "hm.py durum", hata + ipucu)
    gonder = a.gonder_sunucu or os.environ.get("HM_GONDER_SUNUCU")
    if gonder:
        sonuc = ssh_adi_denetle(rapor, "gönderim anahtarı", gonder, a.ssh_config)
        for d in (sonuc[1] if sonuc else []):
            r = kos(["ssh-keygen", "-y", "-P", "", "-f", d])
            if r.returncode == 0:
                rapor.ekle("HATA", "gönderim anahtarı", f"{d} PAROLASIZ; parolasız gönderim anahtarı ajan ya da bot tarafından kullanılabilir")
            else:
                rapor.ekle("TAMAM", "gönderim anahtarı", f"{d} parolalı")
    if a.zamanlayici:
        bildirim_denetle(rapor, None, None, a.zamanlayici, kullanici_servisi=True)
    return ozet(rapor)


def ozet(rapor):
    hata = sum(s == "HATA" for s, _, _ in rapor.satirlar)
    uyari = sum(s == "UYARI" for s, _, _ in rapor.satirlar)
    print(f"Sonuç: {hata} hata, {uyari} uyarı.")
    return rapor.kod()


def main(argv=None):
    p = argparse.ArgumentParser(description="Kovan kurulum ve sağlık denetimi (yalnız okur).")
    alt = p.add_subparsers(dest="kip", required=True)
    s = alt.add_parser("sunucu", help="kapının durduğu makinede")
    s.add_argument("--kullanici", default="kovan")
    s.add_argument("--kapi-dizini", default="/opt/hivemind-kapi")
    s.add_argument("--kapi-sahibi", default="root", help="kapı dosyalarının beklenen sahibi")
    s.add_argument("--ayar", help="kapi.json (varsayılan: ~kovan/kapi.json)")
    s.add_argument("--yetkili", help="authorized_keys (varsayılan: ~kovan/.ssh/authorized_keys)")
    s.add_argument("--bildirim-ayar", help="bildir.py ayarı (bot anahtarı taşır)")
    s.add_argument("--zamanlayici", help="sistem zamanlayıcısı, ör. hivemind-bildir.timer")
    s.add_argument("--ara", nargs="*", default=["/home"], help="ikinci klon aranacak kökler (boş: arama)")
    s.add_argument("--ag", action="store_true", help="depoya yazma iznini push --dry-run ile dene")
    i = alt.add_parser("istemci", help="kapıyı kullanan makinede")
    i.add_argument("--hm", default="/opt/hivemind-kapi/hm.py")
    i.add_argument("--sunucu", help="kapının SSH adı (varsayılan HM_SUNUCU ya da ~/.config/hm.json)")
    i.add_argument("--gonder-sunucu", help="parolalı gönderim anahtarının SSH adı (varsayılan HM_GONDER_SUNUCU)")
    i.add_argument("--zamanlayici", help="kullanıcı zamanlayıcısı, ör. kovan-kopru.timer")
    i.add_argument("--ssh-config", help=argparse.SUPPRESS)
    a = p.parse_args(argv)
    return sunucu(a) if a.kip == "sunucu" else istemci(a)


if __name__ == "__main__":
    sys.exit(main())
