KURAN TV  -  TUM KURAN (604 sayfa + Fatiha)  -  Android TV / TV box, kumanda ile

KUMANDA TUSLARI
  Asagi / Yukari : sonraki / onceki bolum (sayfa sonunda/basinda sayfa atlar)
  1 / 2          : onceki / sonraki sayfa
  4 / 5          : onceki / sonraki bolum (ok tuslari gibi)
  7 / 8          : yaziyi kucult / buyut. Ust baslikta "Yazi 4 / 6 (%250)" yazar:
                   6 kademeden hangisi ve sayfanin tamami ekrana sigdiginda %100 olmak uzere buyutme orani.
  0              : sayfa arama alanini acar; kendisi kapanmaz.
                   Numarayi yaz, 9'a bas: sayfaya gider. Sol ok: son rakami sil. Geri: iptal.
  Enter / OK, 3  : ekrani parlaklastirir (goz yormaz).
  6              : ekrani koyulastirir.
  Sag ok, Geri   : cikis. Tekrar acinca kaldigin yer (sayfa, bolum, yazi boyutu, parlaklik) hatirlanir.
  Ust baslik: Sure adi | Sayfa | Bolum x / y | Cuz | Yazi kademesi (%).

ADIM 1 - APK'yi yap ("DERLE" DUGMESI)  [bir kez]
  a) github.com'da ucretsiz hesap ac, yeni DEPO (repository) olustur.
  b) Bu klasorun icindekileri depoya yukle ("Add file > Upload files"; .github klasoru dahil).
     (veri.zip ve KURAN.pdf yuklenmez, gerekmez.)
  c) Ustte "Actions" > soldaki "APK derle" > sagdaki "Run workflow" > yesil "Run workflow".
  d) 15-30 dk sonra bitince calismanin sayfasinda en altta "Artifacts > KuranTV-apk" indir,
     zip'i ac -> .apk dosyasi.
ADIM 2 - veri.zip (sayfa resimleri, ~256 MB)
  Hazir veri.zip verildi. Kendin uretmek istersen: KURAN.pdf'i bu klasore koy,
  1_sayfalari_hazirla.bat'a cift tikla.
ADIM 3 - TV kutusuna kur (en kolay yol: USB bellek)
  1. APK'yi ve veri.zip'i USB belleğin ANA KLASORUNE kopyala (bellek FAT32 veya exFAT).
  2. Kutuya tak. Ayarlar > Guvenlik > "Bilinmeyen kaynaklar" (Unknown sources) ac.
  3. Kutudaki "Dosya Yoneticisi" ile USB'yi ac, APK'ya OK bas > Yukle.
     (Dosya yoneticisi yoksa: ES Dosya Gezgini / X-plore APK'sini once ayni yontemle kur.)
  4. Uygulamayi ac. "Dosya erisim izni" sorarsa IZIN VER'e bas.
     Uygulama veri.zip'i USB'de kendisi bulur ve ILK ACILISTA BIR KEZ acar (1-5 dakika surebilir,
     kutuda en az ~600 MB bos yer gerekir). Sonra USB'yi cikarabilirsin; bir daha gerekmez.
  Alternatif (Wi-Fi): adb connect KUTU_IP:5555 ; adb install KuranTV.apk ;
     adb push veri.zip /sdcard/
  Not: en az Android 5.0 gerekir (yaklasik 2015 ve sonrasi kutular).

BILMEN GEREKENLER
  - Sayfa numaralari kitaptaki BASILI numaralardir (PDF sayfasi - 2). Fatiha sayfasi "0"dir.
  - Ust baslikta gorunen sure adi, o sayfanin basliginda yazan suredir (bir sayfada birden
    cok sure varsa sayfa basligindaki).
  - Sure levhalari (kirmizi/mavi suslu kutular) bolunmez, bir butun olarak gosterilir.
