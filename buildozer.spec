[app]
title = Kuran TV
package.name = kurantv
package.domain = org.kurantv
source.dir = .
source.include_exts = py
# Sayfa resimleri APK'ya GOMULMEZ (261 MB); ayri "veri.zip" ile USB'den gelir
source.exclude_dirs = veri, bin, .buildozer, .github, __pycache__, .git
source.exclude_patterns = hazirla.py, *.bat, *.sh, *.zip, *.pdf
version = 1.0

# Python 3.11: p4a v2024.01.21 etiketi Python 3.11 ile gelir
requirements = python3,kivy==2.3.0
p4a.branch = v2024.01.21

orientation = landscape
fullscreen = 1

# USB bellek / SD karttan veri.zip okumak icin
android.permissions = READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE

# Eski TV kutulari: Android 5.0 (API 21) ve ustu, 32 bit ve 64 bit islemci.
# api=29: Android 11+ kutularda da USB'ye erisim izni eskisi gibi calisir.
android.minapi = 21
android.api = 29
android.build_tools_version = 34.0.0
android.ndk = 25b
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True

# Android TV ana ekraninda (Leanback) uygulama simgesi gorunsun
android.manifest.intent_filters = intent_filters.xml

[buildozer]
log_level = 2
warn_on_root = 1
