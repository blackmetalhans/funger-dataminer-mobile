# Funger Dataminer Mobile (`funger-dataminer-mobile`)

[![License: MIT](https://img.shields.io/badge/License-MIT-3a3347?style=for-the-badge)](./LICENSE)
[![Platform: Android WebView + Python](https://img.shields.io/badge/Platform-Android%20%7C%20Python%203.10+-8b1e24?style=for-the-badge)](#quick-start)

> ## ⚠️ PLEASE BUY THE ORIGINAL GAMES
>
> **This repository does NOT contain APKs, copyrighted sprites, audio, maps, or JSON databases from *Fear & Hunger* or *Fear & Hunger 2: Termina*.**
> It provides original, dependency-free Python tooling (`stdlib` only) so players and researchers can generate their own offline dual-game explorer and stream sprites locally over USB/ADB from **their own legally purchased copies**.
>
> Support **Miro Haverinen (Orange)**:
> - *Fear & Hunger*: https://mirohaver.itch.io/fear-and-hunger
> - *Fear & Hunger 2: Termina*: https://store.steampowered.com/app/2171440/Fear__Hunger_2_Termina/

## Features

- **100% Python Standard Library (`zero pip dependencies`)**: streams sprites and database metadata straight out of APK ZIP archives or PC `www/` directories using `< 20 MB RAM`.
- **Android WebView Safe**: generates an inline-payload offline explorer with `50`-card DOM pagination and zero `fetch('file://')` CORS traps.
- **Standalone APK Packaging Ready**: works both over `adb reverse tcp:8777 tcp:8777` (with live sprite gallery streaming) and as a tiny offline Android WebView APK built from your own shell.

## Repository Structure

```text
funger-dataminer-mobile/
├── scripts/
│   ├── build_dataminer_html.py     # Offline dual-game explorer + .rpgsave Save Editor generator
│   ├── pack_webp_sprites.py        # Multi-threaded WebP packer + .rpgmvp XOR decryptor (Pillow)
│   ├── lz_string_min.js            # Vendored LZString for offline .rpgsave decompression/recompression
│   └── sprite_stream_server.py     # Stdlib HTTP server (<20 MB RAM) streaming sprites from legal PC/APK copies
├── tests/
│   └── test_dataminer.py           # Unit tests on synthetic RPG Maker MV fixtures
├── .gitignore
├── LICENSE
└── README.md
```

## Quick Start

```bash
# 1. (Optional) Pack decrypted offline WebP sprites into out/img_pack/
python scripts/pack_webp_sprites.py --termina-apk /path/to/termina.apk --fh1-apk /path/to/fh1.apk --out-img-pack out/img_pack --manifest out/sprite_manifest.json

# 2. Build self-contained offline HTML (with Save Editor + optional sprite manifest)
python scripts/build_dataminer_html.py --termina-apk /path/to/termina.apk --fh1-www /path/to/fh1/www --sprite-manifest out/sprite_manifest.json -o out/index.html

# 3. (Optional) Serve live sprites & explorer to your phone over USB
python scripts/sprite_stream_server.py --termina-apk /path/to/termina.apk --fh1-www /path/to/fh1/www --html out/index.html --port 8777
adb reverse tcp:8777 tcp:8777
```

> **Android WebView Shell Note:** If packaging inside an Altimit RPG Maker MV Android wrapper, remove the `computeScroll()`, `overScrollBy(...)`, and `scrollTo(II)V` overrides in `WebPlayerView.smali` so native touch scrolling works smoothly.

## Credits

- **Miro Haverinen (Orange)** — Creator of *Fear & Hunger* and *Fear & Hunger 2: Termina*.
- **Chokage** — Author of the Android RPG Maker MV ports that inspired mobile tooling support.
- Sister toolkit: **[termina-mobile-admin-suite](https://github.com/blackmetalhans/termina-mobile-admin-suite)** (touch-friendly `TerminaAdminDebug.js` & `FungerMobilePerf.js`).
