# -*- coding: utf-8 -*-
"""
KuranTV - Android TV / TV box için kumanda ile çalışan Kuran okuyucu.
Python 3.11 + Kivy.  Fare gerekmez.

Tuşlar
  Aşağı / Yukarı : sonraki / önceki bölüm (sayfa başında/sonunda sayfa atlar)
  1 / 2          : önceki / sonraki sayfa
  4 / 5          : önceki / sonraki bölüm
  7 / 8          : yazıyı küçült / büyüt (bölümler yeniden düzenlenir)
  Enter / OK, 3  : ekranı parlaklaştır (göz yormaması için)
  6              : ekranı koyulaştır
  Sağ ok         : programdan çıkış
  0              : sayfa arama alanını açar (kendisi kapanmaz)
  0 uzun bas     : çıkış (arama açıkken de çıkar)
  Geri           : (aramada) iptal, (okurken) çıkış - kaldığın yer hatırlanır
"""
import os
import json
import time
import threading
import zipfile
from collections import OrderedDict

from kivy.config import Config
from kivy.utils import platform

if platform != "android":                      # bilgisayarda denemek için pencere
    Config.set("graphics", "width", "1280")
    Config.set("graphics", "height", "720")
Config.set("kivy", "exit_on_escape", "0")       # Geri/ESC'yi kendimiz yönetiyoruz
Config.set("input", "mouse", "mouse,disable_multitouch")

from kivy.app import App                        # noqa: E402
from kivy.clock import Clock                    # noqa: E402
from kivy.core.image import Image as CoreImage  # noqa: E402
from kivy.core.window import Window             # noqa: E402
from kivy.graphics import Color, Rectangle      # noqa: E402
from kivy.uix.floatlayout import FloatLayout    # noqa: E402
from kivy.uix.label import Label                # noqa: E402

import mantik                                   # noqa: E402

KLASOR = os.path.dirname(os.path.abspath(__file__))
OTOMATIK_GIT_SN = 0          # eski yer tutucu (artık kullanılıyor değil)
ARAMA_BEKLEME_SN = 2.0       # aramada: son rakmadan sonra bu süre beklenir, sonra git
ZIRO_UZUN_Sn = 3.0           # 0'a basılı tutma süresi: kısa ise arama açar, uzun ise çıkar
ZIRO_UZUN = {48}
ONBELLEK_MAX = 40            # bellekte tutulan satır resmi sayısı (eski kutular için düşük)

# ---- tuş kodları (Kivy + ham SDL + Android kumanda) ------------------------------
YUKARI = {273, 1073741906}
ASAGI = {274, 1073741905}
SOL = {276, 1073741904}
SAG = {277, 1073741903}
TAMAM = {13, 271, 1073741912, 1073741925, 23}     # Enter, keypad enter, SELECT, DPAD merkez
GERI = {27, 1073742094}                            # ESC / Android Geri
SIL = {8, 127}
SAYFA_YUKARI = {280, 1073741899}                   # kumandada CH+/PgUp varsa
SAYFA_ASAGI = {281, 1073741902}
SC_YUKARI, SC_ASAGI, SC_SOL, SC_SAG, SC_TAMAM = {82}, {81}, {80}, {79}, {40, 88, 119}
KARANLIK_ADIM = 0.08                          # her basışta parlaklık adımı
KARANLIK_MAX = 0.72                           # en koyu hal (yazı yine okunur)


def rakam(key, codepoint):
    if codepoint and len(codepoint) == 1 and codepoint in "0123456789":
        return codepoint
    if 48 <= key <= 57:
        return chr(key)
    if 256 <= key <= 265:                           # sayısal tuş takımı
        return str(key - 256)
    return None


def ekrani_acik_tut():
    """TV ekran koruyucusu okurken devreye girmesin (yalnız Android)."""
    Window.allow_screensaver = False
    if platform != "android":
        return
    try:
        from android.runnable import run_on_ui_thread
        from jnius import autoclass

        @run_on_ui_thread
        def ac():
            act = autoclass("org.kivy.android.PythonActivity").mActivity
            lp = autoclass("android.view.WindowManager$LayoutParams")
            act.getWindow().addFlags(lp.FLAG_KEEP_SCREEN_ON)
        ac()
    except Exception:
        pass


class Okuyucu(FloatLayout):
    def __init__(self, veri, durum_yolu, **kw):
        super().__init__(**kw)
        self.veri = veri
        with open(os.path.join(veri, "sayfalar.json"), encoding="utf-8") as f:
            d = json.load(f)
        self.kaynak_g = d["genislik"]
        self.sayfalar = d["sayfalar"]
        self.no_idx = {p["no"]: i for i, p in enumerate(self.sayfalar)}
        self.ort_h = mantik.ort_satir_yuksekligi(self.sayfalar)
        self.durum_yolu = durum_yolu
        self.onbellek = OrderedDict()

        # kayıtlı yer (çıkıp girince kaldığın yerden devam)
        durum = self._durum_oku()
        self.sayfa_i = self.no_idx.get(durum.get("sayfa"), 0)
        self.ilk_satir = int(durum.get("satir", 0))
        self.yazi = int(durum.get("yazi", mantik.VARSAYILAN_SATIR))
        self.karanlik = max(0.0, min(KARANLIK_MAX, float(durum.get("karanlik", 0.0))))

        self.ara_acik = False
        self.ara_rakamlar = ""
        self.ara_zamanlayici = None
        self.katman = None
        self._son_tus = (None, 0.0)
        self._ziro = (False, 0.0, 0)          # (basili, basilan_zaman, say)
        self._ziro_bas = 0.0

        self.baslik = Label(markup=True, color=(1, 1, 1, 1), halign="center", valign="middle",
                            size_hint=(None, None))
        self.altyazi = Label(color=(0.78, 0.78, 0.78, 1), halign="center", valign="middle",
                             size_hint=(None, None))
        self.add_widget(self.baslik)
        self.add_widget(self.altyazi)

        self.bind(size=lambda *a: self.duzeni_kur())
        Window.bind(on_key_down=self.tus_asagi, on_keyboard=self.tus_klavye)

    # ------------------------------------------------------------ kalıcılık
    def _durum_oku(self):
        try:
            with open(self.durum_yolu, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def durumu_kaydet(self):
        try:
            p = self.sayfalar[self.sayfa_i]
            with open(self.durum_yolu, "w", encoding="utf-8") as f:
                json.dump({"sayfa": p["no"], "satir": self.bolumler[self.bolum][0],
                           "yazi": self.kapasite_hedef, "karanlik": round(self.karanlik, 3)}, f)
        except Exception:
            pass

    # ------------------------------------------------------------- düzen
    def duzeni_kur(self):
        sw, sh = self.size
        if sw < 50 or sh < 50:
            return
        self.ust_h, self.alt_h, self.bosluk = sh * 0.09, sh * 0.055, sh * 0.02
        self.kul_y = sh - self.ust_h - self.alt_h - 2 * self.bosluk
        self.kademeler = mantik.kademeleri_hesapla(
            sw, sh, self.kaynak_g, self.ort_h, sw * 0.02, self.kul_y)
        self.kademe = mantik.en_yakin_kademe(self.kademeler, self.yazi)
        yer = self.bolumler[self.bolum][0] if hasattr(self, "bolumler") else self.ilk_satir
        self.bolumleri_kur(yer)
        self.yazi = self.kapasite_hedef
        self.ciz()

    @property
    def kapasite_hedef(self):
        return self.kademeler[self.kademe][1]

    def bolumleri_kur(self, yer_satir=0):
        """Geçerli sayfayı bölümlere ayırır. Ölçek, en uzun bölüm ekrana tam sığacak
        şekilde (en çok kademe ölçeği kadar) ayarlanır; böylece harf/satır kesilmez."""
        satirlar = self.sayfalar[self.sayfa_i]["satirlar"]
        self.bolumler = mantik.bolumlere_ayir_agirlikli(
            [x["h"] for x in satirlar], self.ort_h, self.kapasite_hedef)
        en_uzun = max(sum(s["h"] for s in satirlar[a:b]) for a, b in self.bolumler)
        self.olcek = min(self.kademeler[self.kademe][0], self.kul_y / float(en_uzun))
        self.bolum = mantik.bolum_bul(self.bolumler, yer_satir)

    # --------------------------------------------------------------- çizim
    def doku(self, ad):
        t = self.onbellek.get(ad)
        if t is None:
            t = CoreImage(os.path.join(self.veri, ad)).texture
            self.onbellek[ad] = t
            while len(self.onbellek) > ONBELLEK_MAX:
                self.onbellek.popitem(last=False)
        else:
            self.onbellek.move_to_end(ad)
        return t

    def ciz(self):
        sw, sh = self.size
        p = self.sayfalar[self.sayfa_i]
        a, b = self.bolumler[self.bolum]
        sat = p["satirlar"][a:b]
        bg = [c / 255.0 for c in p["bg"]]
        Window.clearcolor = (bg[0], bg[1], bg[2], 1)

        self.canvas.before.clear()
        with self.canvas.before:
            Color(*bg)
            Rectangle(pos=self.pos, size=self.size)
            # satırlar: ekran ortasında, dikeyde de ortalı
            gen = int(round(self.kaynak_g * self.olcek))
            toplam = sum(int(round(s["h"] * self.olcek)) for s in sat)
            y = self.y + self.alt_h + self.bosluk + (self.kul_y + toplam) / 2.0
            x = self.x + (sw - gen) // 2
            Color(1, 1, 1, 1)
            for s in sat:
                h = int(round(s["h"] * self.olcek))
                y -= h
                Rectangle(texture=self.doku(s["d"]), pos=(x, int(y)), size=(gen, h))
            # üst başlık ve alt ipucu şeritleri
            Color(0.06, 0.24, 0.19, 1)
            Rectangle(pos=(self.x, self.top - self.ust_h), size=(sw, self.ust_h))
            Color(0.10, 0.10, 0.10, 1)
            Rectangle(pos=(self.x, self.y), size=(sw, self.alt_h))

        # parlaklık: içeriğin ve yazıların üstüne yarı saydam siyah katman
        self.canvas.after.clear()
        with self.canvas.after:
            Color(0, 0, 0, self.karanlik)
            Rectangle(pos=self.pos, size=self.size)

        self.baslik.pos = (self.x, self.top - self.ust_h)
        self.baslik.size = (sw, self.ust_h)
        oran = int(round(100.0 * self.kademeler[self.kademe][0] / self.kademeler[0][0]))
        self.baslik.text = ("[b]%s[/b]   |   Sayfa [b]%d[/b]   |   Bölüm [b]%d / %d[/b]   |   Cüz %d"
                            "   |   Yazı [b]%d / %d[/b]  (%%%d)") % (
            p["sure"], p["no"], self.bolum + 1, len(self.bolumler), p["cuz"],
            self.kademe + 1, len(self.kademeler), oran)
        # yazıyı ekrana sığdır: doğal genişliği ölç (text_size kapalıyken), gerekirse küçült
        self.baslik.text_size = (None, None)
        self.baslik.font_size = int(sh * 0.046)
        self.baslik.texture_update()
        while self.baslik.texture_size[0] > sw * 0.97 and self.baslik.font_size > sh * 0.025:
            self.baslik.font_size = int(self.baslik.font_size * 0.94)
            self.baslik.texture_update()
        self.baslik.text_size = self.baslik.size
        self.altyazi.pos = (self.x, self.y)
        self.altyazi.size = (sw, self.alt_h)
        self.altyazi.text_size = self.altyazi.size
        self.altyazi.font_size = int(sh * 0.03)
        self.altyazi.text = ("1/2: sayfa   |   4/5: bölüm   |   7/8: küçült/büyüt   |   "
                             "0: ara   |   OK/6: parlaklık   |   Sağ ok: çıkış")
        self.durumu_kaydet()
        Clock.unschedule(self.onyukle)
        Clock.schedule_once(self.onyukle, 0.25)

    def onyukle(self, dt):
        """Bir sonraki bölümün resimlerini önceden yükle (geçiş anında takılma olmasın)."""
        try:
            if self.bolum + 1 < len(self.bolumler):
                a, b = self.bolumler[self.bolum + 1]
                sat = self.sayfalar[self.sayfa_i]["satirlar"][a:b]
            elif self.sayfa_i + 1 < len(self.sayfalar):
                sat = self.sayfalar[self.sayfa_i + 1]["satirlar"][: self.kapasite_hedef]
            else:
                return
            for s in sat:
                self.doku(s["d"])
        except Exception:
            pass

    # --------------------------------------------------------- gezinme
    def asagi(self):
        if self.bolum + 1 < len(self.bolumler):
            self.bolum += 1
        elif self.sayfa_i + 1 < len(self.sayfalar):
            self.sayfa_i += 1
            self.bolumleri_kur(0)
        self.ciz()

    def yukari(self):
        if self.bolum > 0:
            self.bolum -= 1
        elif self.sayfa_i > 0:
            self.sayfa_i -= 1
            self.bolumleri_kur(10 ** 6)            # önceki sayfanın son bölümü
        self.ciz()

    def sayfa_degistir(self, yon):
        yeni = self.sayfa_i + yon
        if 0 <= yeni < len(self.sayfalar):
            self.sayfa_i = yeni
            self.bolumleri_kur(0)
            self.ciz()

    def yakinlastir(self, yon):
        yeni = max(0, min(len(self.kademeler) - 1, self.kademe + yon))
        if yeni == self.kademe:
            return
        yer = self.bolumler[self.bolum][0]          # okuduğun satır korunur
        self.kademe = yeni
        self.yazi = self.kapasite_hedef
        self.bolumleri_kur(yer)
        self.ciz()

    def parlaklik_degistir(self, yon):
        """yon=-1 parlaklaştır (karanlık azalır), yon=+1 koyulaştır."""
        yeni = round(self.karanlik + yon * KARANLIK_ADIM, 3)
        yeni = max(0.0, min(KARANLIK_MAX, yeni))
        if yeni == self.karanlik:
            return
        self.karanlik = yeni
        self.ciz()

    # ------------------------------------------------------------ arama
    def ara_ac(self):
        self.ara_acik, self.ara_rakamlar = True, ""
        self._ziro = (False, 0.0, 0)
        self._ziro_bas = 0.0
        sw, sh = self.size
        self.katman = FloatLayout(size=self.size, pos=self.pos)
        with self.katman.canvas.before:
            Color(0.02, 0.05, 0.04, 0.97)
            Rectangle(pos=self.pos, size=self.size)

        def yaz(text, yuk, oran, renk=(1, 1, 1, 1), bold=False):
            l = Label(text=text, font_size=int(sh * oran), color=renk, bold=bold,
                      halign="center", valign="middle", size=(sw, sh * 0.12),
                      size_hint=(None, None), markup=True)
            l.text_size = l.size
            l.pos = (self.x, sh * yuk)
            self.katman.add_widget(l)
            return l
        yaz("SAYFA ARA", 0.78, 0.07, (0.85, 0.85, 0.85, 1))
        self.ara_sayi = yaz("_", 0.52, 0.2, bold=True)
        self.ara_sayi.size = (sw, sh * 0.25)
        self.ara_sayi.text_size = self.ara_sayi.size
        self.ara_bilgi = yaz("", 0.36, 0.06, (0.6, 1, 0.7, 1))
        yaz("Numarayı yaz  •  2 saniye bekle: sayfaya git  •  0 uzun bas: çık", 0.12, 0.03,
            (0.75, 0.75, 0.75, 1))
        self.add_widget(self.katman)
        self.ara_yenile()

    def ara_kapat(self):
        if self.ara_zamanlayici:
            self.ara_zamanlayici.cancel()
            self.ara_zamanlayici = None
        self.ara_acik, self.ara_rakamlar = False, ""
        if self.katman:
            self.remove_widget(self.katman)
            self.katman = None

    def ara_yenile(self):
        self.ara_sayi.text = (self.ara_rakamlar or "") + "_"
        if not self.ara_rakamlar:
            self.ara_bilgi.text = ""
            return
        no = int(self.ara_rakamlar)
        i = self.no_idx.get(no)
        if i is None:
            enk, enb = self.sayfalar[0]["no"], self.sayfalar[-1]["no"]
            self.ara_bilgi.color = (1, 0.7, 0.4, 1)
            self.ara_bilgi.text = "Sayfa %d yok  (%d - %d arası)" % (no, enk, enb)
        else:
            self.ara_bilgi.color = (0.6, 1, 0.7, 1)
            self.ara_bilgi.text = "Sayfa %d   -   %s" % (no, self.sayfalar[i]["sure"])

    def ara_git(self, *a):
        if self.ara_zamanlayici:
            self.ara_zamanlayici.cancel()
            self.ara_zamanlayici = None
        if not self.ara_rakamlar:
            return
        if self.ara_zamanlayici:                      # kullanıcı yazmaya devam ediyor
            return
        i = self.no_idx.get(int(self.ara_rakamlar))
        if i is None:
            return                                   # geçersiz: gitme, kullanıcı düzeltsin
        self.ara_kapat()
        self.sayfa_i = i
        self.bolumleri_kur(0)
        self.ciz()

    def _ara_bit(self, dt):
        """2 saniye boyunca rakam değişmediyse sayfaya git."""
        self.ara_zamanlayici = None
        if self.ara_acik and self.ara_rakamlar:
            self.ara_git()

    def ara_tus(self, key, sc, cp):
        r = rakam(key, cp)
        maks = len(str(max(p["no"] for p in self.sayfalar)))
        if r is not None:
            if len(self.ara_rakamlar) < maks:
                self.ara_rakamlar += r
            if self.ara_zamanlayici:
                self.ara_zamanlayici.cancel()
                self.ara_zamanlayici = None
            self.ara_yenile()
            self.ara_zamanlayici = Clock.schedule_once(self._ara_bit, ARAMA_BEKLEME_SN)
        elif (key in ASAGI or key in YUKARI or sc in SC_ASAGI or sc in SC_YUKARI
              or key in TAMAM or sc in SC_TAMAM):
            self.ara_zamanlayici = None
            self.ara_git()                                # aşağı/yukarı ok: sayfaya git
        elif key in SOL or key in SIL or sc in SC_SOL:
            self.ara_rakamlar = self.ara_rakamlar[:-1]       # numaraları sil
            if self.ara_zamanlayici:
                self.ara_zamanlayici.cancel()
                self.ara_zamanlayici = None
            self.ara_yenile()
        elif key in GERI:
            self.ara_zamanlayici = None
            if self.ara_rakamlar:
                self.ara_rakamlar = ""
                self.ara_yenile()
            else:
                self.ara_kapat()

    def tus_klavye(self, win, key, sc, cp, mod):
        # on_key_down zaten işledi; yalnız Android Geri tuşu bazen sadece buraya gelir
        if key in GERI:
            return self.tus_isle(key, sc, cp)
        return False

    def tus_asagi(self, win, key, sc, cp, mod):
        return self.tus_isle(key, sc, cp)

    def tus_isle(self, key, sc, cp):
        simdi = time.time()
        if self._son_tus[0] == key and simdi - self._son_tus[1] < 0.008:
            return True                                      # aynı tuşun çift gelmesini engelle
        self._son_tus = (key, simdi)
        if key in ZIRO_UZUN:
            if not self._ziro[0]:
                if self.ara_acik:                            # arama açıkken 0 uzun bas: çık
                    self.durumu_kaydet()
                    App.get_running_app().stop()
                self._ziro = (True, simdi, 1)
                self._ziro_bas = simdi
                return True
            self._ziro = (False, 0.0, 0)
            if simdi - self._ziro_bas < ZIRO_UZUN_Sn:
                self.ara_ac()                                # kısa basış: arama aç
            else:
                self.durumu_kaydet()
                App.get_running_app().stop()                  # uzun basış: çık
            return True
        if self.ara_acik:
            self.ara_tus(key, sc, cp)
            return True
        r = rakam(key, cp)
        if r == "0" and key != 48:
            self._ziro = (False, 0.0, 0)
            self.ara_ac()
        elif r == "1":
            self.sayfa_degistir(-1)
        elif r == "2":
            self.sayfa_degistir(+1)
        elif r == "4":
            self.yukari()                                 # önceki bölüm
        elif r == "5":
            self.asagi()                                  # sonraki bölüm
        elif r == "7":
            self.yakinlastir(-1)
        elif r == "8":
            self.yakinlastir(+1)
        elif r == "6":
            self.parlaklik_degistir(+1)                   # koyulaştır
        elif r == "3":
            self.parlaklik_degistir(-1)                   # parlaklaştır
        elif key in ASAGI or sc in SC_ASAGI:
            self.asagi()
        elif key in YUKARI or sc in SC_YUKARI:
            self.yukari()
        elif key in SAYFA_ASAGI:
            self.sayfa_degistir(+1)
        elif key in SAYFA_YUKARI:
            self.sayfa_degistir(-1)
        elif key in TAMAM or sc in SC_TAMAM:
            self.parlaklik_degistir(-1)                   # OK / Enter: parlaklaştır
        elif key in SAG or sc in SC_SAG:
            self.durumu_kaydet()
            App.get_running_app().stop()                  # sağ ok: çıkış
        elif key in GERI:
            self.durumu_kaydet()
            App.get_running_app().stop()
        else:
            return False
        return True

YOK_MESAJI = ("Kuran sayfa verisi bulunamadı.\n\n"
              "veri.zip dosyasını USB belleğin ana klasörüne koyup kutuya takın.\n"
              "Uygulama kendisi bulur; birkaç saniye bekleyin.\n\n"
              "Çıkmak için Geri tuşu.")


def dis_kokler():
    """Veri dosyasının olabileceği klasörler (iç depolama, USB bellek, SD kart)."""
    temel = []
    if platform == "android":
        try:
            from jnius import autoclass
            act = autoclass("org.kivy.android.PythonActivity").mActivity
            temel.append(act.getExternalFilesDir(None).getAbsolutePath())
        except Exception:
            pass
        temel += ["/sdcard", "/storage/emulated/0", "/storage/self/primary", "/mnt/sdcard"]
        for ust in ("/storage", "/mnt/media_rw", "/mnt"):      # USB bellek / SD kart
            try:
                temel += [os.path.join(ust, x) for x in sorted(os.listdir(ust))]
            except Exception:
                pass
    else:
        temel += [os.getcwd(), KLASOR, os.path.expanduser("~/Downloads")]
    kokler = []
    for b in temel:
        for alt in ("", "Download", "KuranTV"):
            y = os.path.join(b, alt) if alt else b
            if y not in kokler:
                kokler.append(y)
    return kokler


def veri_bul(user_dir):
    """('hazir', klasör) | ('zip', dosya) | (None, None)"""
    ic = os.path.join(user_dir, "veri")
    if os.path.exists(os.path.join(ic, "tamam.txt")) and os.path.exists(os.path.join(ic, "sayfalar.json")):
        return "hazir", ic                                     # daha önce açılmış
    paket = os.path.join(KLASOR, "veri")
    if os.path.exists(os.path.join(paket, "sayfalar.json")):
        return "hazir", paket                                  # APK ile birlikte gelen (deneme)
    kokler = dis_kokler()
    for k in kokler:
        z = os.path.join(k, "veri.zip")
        if os.path.isfile(z):
            return "zip", z
    for k in kokler:
        d = os.path.join(k, "veri")
        if os.path.exists(os.path.join(d, "sayfalar.json")):
            return "hazir", d                                  # açılmış klasör doğrudan kopyalanmış
    return None, None


class Acilis(FloatLayout):
    """Veriyi bulur; veri.zip varsa ilk açılışta bir kez açar, sonra okuyucuyu başlatır."""
    def __init__(self, app, **kw):
        super().__init__(**kw)
        self.app = app
        self.mesgul = False
        with self.canvas.before:
            Color(0.06, 0.24, 0.19, 1)
            self.bg = Rectangle(pos=self.pos, size=self.size)
        self.mesaj = Label(color=(1, 1, 1, 1), halign="center", valign="middle")
        self.add_widget(self.mesaj)
        self.bind(size=self.yerles, pos=self.yerles)
        Window.bind(on_key_down=self.tus)
        self.yaz("Başlıyor...")

    def yerles(self, *a):
        self.bg.pos, self.bg.size = self.pos, self.size
        self.mesaj.size = self.size
        self.mesaj.pos = self.pos
        self.mesaj.text_size = (self.width * 0.9, self.height * 0.9)
        self.mesaj.font_size = int(self.height * 0.05)

    def yaz(self, metin):
        self.mesaj.text = metin

    def tus(self, win, key, sc, cp, mod):
        if key in GERI:
            App.get_running_app().stop()
            return True
        return False

    def ara(self, *a):
        if self.mesgul:
            return
        tur, yol = veri_bul(self.app.user_data_dir)
        if tur == "hazir":
            self.bitir(yol)
        elif tur == "zip":
            self.mesgul = True
            self.yaz("Kuran sayfaları ilk kez hazırlanıyor...\nLütfen bekleyin, uygulama kapatılmasın.\n\n%0")
            threading.Thread(target=self.cikar, args=(yol,), daemon=True).start()
        else:
            self.yaz(YOK_MESAJI)
            Clock.schedule_once(self.ara, 3)                    # USB sonradan takılırsa

    def cikar(self, zip_yolu):
        try:
            hedef = self.app.user_data_dir
            with zipfile.ZipFile(zip_yolu) as z:
                adlar = z.namelist()
                n = len(adlar)
                for i, ad in enumerate(adlar):
                    z.extract(ad, hedef)
                    if i % 150 == 0:
                        Clock.schedule_once(lambda dt, i=i: self.yaz(
                            "Kuran sayfaları ilk kez hazırlanıyor...\nLütfen bekleyin, uygulama kapatılmasın.\n\n%%%d"
                            % (100 * i // n)), 0)
            with open(os.path.join(hedef, "veri", "tamam.txt"), "w") as f:
                f.write("ok")
            Clock.schedule_once(lambda dt: self.bitir(os.path.join(hedef, "veri")), 0)
        except Exception as e:
            msg = str(e)
            def hata(dt):
                self.mesgul = False
                self.yaz("Veri açılamadı:\n%s\n\n(Kutuda boş yer var mı? veri.zip bozuk olabilir.)" % msg)
                Clock.schedule_once(self.ara, 8)
            Clock.schedule_once(hata, 0)

    def bitir(self, veri_yolu):
        Window.unbind(on_key_down=self.tus)
        self.app.okuyucuyu_ac(veri_yolu)


class KuranTV(App):
    title = "KuranTV"

    def build(self):
        ekrani_acik_tut()
        self.kok = FloatLayout()
        self.acilis = Acilis(self)
        self.kok.add_widget(self.acilis)
        if platform == "android":                               # USB/SD okumak için izin
            try:
                from android.permissions import request_permissions, Permission
                self.acilis.yaz("Dosya erişim izni isteniyor...")
                request_permissions([Permission.READ_EXTERNAL_STORAGE, Permission.WRITE_EXTERNAL_STORAGE],
                                    lambda p, g: Clock.schedule_once(self.acilis.ara, 0.3))
                Clock.schedule_once(self.acilis.ara, 6)         # izin penceresi çıkmazsa
            except Exception:
                Clock.schedule_once(self.acilis.ara, 0.5)
        else:
            Clock.schedule_once(self.acilis.ara, 0.3)
        return self.kok

    def okuyucuyu_ac(self, veri_yolu):
        self.kok.clear_widgets()
        self.okuyucu = Okuyucu(veri_yolu, os.path.join(self.user_data_dir, "durum.json"))
        self.kok.add_widget(self.okuyucu)

    def on_pause(self):
        if getattr(self, "okuyucu", None):
            self.okuyucu.durumu_kaydet()
        return True

    def on_stop(self):
        if getattr(self, "okuyucu", None):
            self.okuyucu.durumu_kaydet()


if __name__ == "__main__":
    KuranTV().run()
