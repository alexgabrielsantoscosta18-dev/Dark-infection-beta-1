[app]
title = Dark Infection
package.name = darkinfection
package.domain = org.darkinfection
source.dir = .
source.include_exts = py,png,wav,ogg
version = 2.0
android.numeric_version = 1
requirements = python3==3.10.12,hostpython3==3.10.12,pygame
orientation = landscape
fullscreen = 1
icon.filename = %(source.dir)s/icon.png
presplash.filename = %(source.dir)s/icon.png
android.presplash_color = #000000
android.api = 34
android.minapi = 24
android.ndk = 25b
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
android.release_artifact = apk
p4a.branch = v2024.01.21
p4a.bootstrap = sdl2

[buildozer]
log_level = 2
warn_on_root = 0
