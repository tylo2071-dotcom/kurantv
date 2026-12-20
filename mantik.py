# -*- coding: utf-8 -*-
"""KuranTV - ekrandan bağımsız mantık (Kivy gerekmez, bilgisayarda test edilebilir)."""
import math
import statistics

# Yakınlaştırma kademeleri: bir bölümde (ekranda) görünmesi istenen satır sayısı.
# Küçük sayı = büyük yazı.  6 tuşu büyütür (satır sayısını azaltır), 5 küçültür.
HEDEF_SATIRLAR = [15, 10, 8, 6, 5, 4, 3]
VARSAYILAN_SATIR = 5          # açılışta: sayfa ~3 bölüme ayrılır


def bolumlere_ayir(satir_sayisi, kapasite):
    """N satırı, her biri en çok `kapasite` satır olacak şekilde DENGELİ böler.
    Örn. 15 satır, kapasite 4 -> [4,4,4,3] ; kapasite 5 -> [5,5,5].
    Dönen: [(ilk_satir, son_satir_dahil_degil), ...]"""
    kapasite = max(1, kapasite)
    s = -(-satir_sayisi // kapasite)           # tavan
    taban, fazla = divmod(satir_sayisi, s)
    sonuc, bas = [], 0
    for i in range(s):
        n = taban + (1 if i < fazla else 0)
        sonuc.append((bas, bas + n))
        bas += n
    return sonuc


def bolumlere_ayir_agirlikli(yukseklikler, birim, kapasite):
    """Şeritleri YÜKSEKLİKLERİNE göre dengeli bölümlere ayırır (süslü sure levhası
    2 satır ağırlığındadır). Her bölüm en çok `kapasite` satır ağırlığında olur.
    Dönen: [(ilk_serit, son_serit_dahil_degil), ...]"""
    TOL = 0.4          # ~%8 pay: bölüm biraz uzun çıkarsa ölçek hafifçe küçülür
    w = [h / float(birim) for h in yukseklikler]
    n, toplam = len(w), sum(w)
    s = max(1, int(math.ceil(toplam / (kapasite + TOL) - 1e-6)))
    while True:
        hedef, bas, sonuc = toplam / s, 0, []
        for k in range(s - 1):
            kum, j, en_iyi, en_fark = 0.0, bas, None, 1e9
            while j < n - (s - 1 - k):
                if j > bas and kum + w[j] > kapasite + TOL:
                    break
                kum += w[j]
                j += 1
                if abs(kum - hedef) < en_fark:
                    en_iyi, en_fark = j, abs(kum - hedef)
            sonuc.append((bas, en_iyi))
            bas = en_iyi
        sonuc.append((bas, n))
        if s >= n or all(sum(w[a:b]) <= kapasite + TOL for a, b in sonuc):
            return sonuc
        s += 1


def kademeleri_hesapla(ekran_g, ekran_y, kaynak_g, ort_satir_h, yan_bosluk, kullanilabilir_y):
    """Ekrana göre kullanılabilir yakınlaştırma kademelerini üretir.
    Her kademe: (olcek, kapasite).  olcek = ekran pikseli / kaynak pikseli.
    Metin kutusu hiçbir zaman ekran genişliğinden büyük olmaz (harf kesilmez):
    olcek <= (ekran_g - 2*yan_bosluk) / kaynak_g."""
    en_buyuk_olcek = (ekran_g - 2 * yan_bosluk) / float(kaynak_g)
    kademeler = []
    for n in HEDEF_SATIRLAR:
        olcek = min(en_buyuk_olcek, kullanilabilir_y / (n * float(ort_satir_h)))
        kapasite = max(1, int(kullanilabilir_y / (olcek * ort_satir_h) + 1e-6))
        if kademeler and abs(kademeler[-1][0] - olcek) < 1e-3:
            continue                            # genişlik sınırına dayandı, tekrar etme
        kademeler.append((olcek, kapasite))
    kademeler.sort(key=lambda k: k[0])
    return kademeler


def en_yakin_kademe(kademeler, hedef_kapasite):
    """Kayıtlı/varsayılan satır sayısına en yakın kademenin indeksi."""
    en_iyi, fark = 0, 10 ** 9
    for i, (_, kap) in enumerate(kademeler):
        if abs(kap - hedef_kapasite) < fark:
            en_iyi, fark = i, abs(kap - hedef_kapasite)
    return en_iyi


def bolum_bul(bolumler, satir):
    """Verilen satırı içeren bölümün indeksi (zoom değişince yerin korunması için)."""
    for i, (a, b) in enumerate(bolumler):
        if a <= satir < b:
            return i
    return len(bolumler) - 1


def ort_satir_yuksekligi(sayfalar):
    """Tipik satır yüksekliği (kaynak piksel): normal sayfaların iç satırlarının medyanı."""
    h = []
    for p in sayfalar:
        if len(p["satirlar"]) >= 10:                 # ilk/son şerit kenar payı yüzünden kısa
            h += [s["h"] for s in p["satirlar"][1:-1]]
    if not h:
        h = [s["h"] for p in sayfalar for s in p["satirlar"]]
    return float(statistics.median(h))
