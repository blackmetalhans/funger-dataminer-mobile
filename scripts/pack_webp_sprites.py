#!/usr/bin/env python3
"""
pack_webp_sprites.py — Multi-threaded offline WebP sprite packer (with .rpgmvp
XOR decryption via System.json encryptionKey) for RPG Maker MV legal copies.
Requires Pillow (`pip install pillow`) only when encoding sprites to WebP.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import io
import json
import re
import zipfile
from pathlib import Path
from typing import Any

CATS = ("enemies", "faces", "sv_actors", "characters", "pictures", "battlebacks2", "titles1", "titles2")
IMG_EXTS = {".png", ".webp", ".jpg", ".jpeg", ".rpgmvp"}


def decrypt_rpgmvp(raw: bytes, key_bytes: bytes | None) -> bytes:
    if len(raw) > 32 and raw[:5] == b"RPGMV" and key_bytes and len(key_bytes) == 16:
        body = raw[16:]
        dec_head = bytes(body[i] ^ key_bytes[i] for i in range(16))
        return dec_head + body[16:]
    return raw


def get_encryption_key_from_zip(zf: zipfile.ZipFile, prefix: str) -> bytes | None:
    try:
        sysd = json.loads(zf.read(prefix + "data/System.json").decode("utf-8", errors="ignore"))
        kh = str(sysd.get("encryptionKey") or "").strip()
        if len(kh) == 32:
            return bytes.fromhex(kh)
    except Exception:
        pass
    return None


def collect_tokens_zip(zf: zipfile.ZipFile, prefix: str) -> set[str]:
    blobs = []
    for name in zf.namelist():
        if name.startswith(prefix + "data/") and name.endswith(".json"):
            try:
                blobs.append(zf.read(name).decode("utf-8", errors="ignore"))
            except Exception:
                pass
    return set(re.findall(r"[a-z0-9_\-\.\!\$\%]+", "\n".join(blobs).lower()))


def collect_tokens_dir(data_dir: Path) -> set[str]:
    blobs = [p.read_text(encoding="utf-8", errors="ignore") for p in data_dir.glob("*.json")]
    return set(re.findall(r"[a-z0-9_\-\.\!\$\%]+", "\n".join(blobs).lower()))


def pack_all(
    termina_apk: Path | None,
    fh1_apk: Path | None,
    fh1_www: Path | None,
    out_img_pack: Path,
    manifest_out: Path,
) -> dict[str, list[dict[str, Any]]]:
    from PIL import Image  # optional runtime dependency only for WebP packing

    out_img_pack.mkdir(parents=True, exist_ok=True)
    jobs: list[tuple[bytes | None, Path | None, Path, str, str, int]] = []
    seen_dst: set[Path] = set()

    def queue_zip(apk_path: Path, game_id: str) -> None:
        with zipfile.ZipFile(apk_path, "r") as zf:
            names = set(zf.namelist())
            pfx = "assets/www/" if any(n.startswith("assets/www/data/") for n in names) else "www/"
            refs = collect_tokens_zip(zf, pfx)
            key = get_encryption_key_from_zip(zf, pfx)
            img_pfx = pfx + "img/"
            for info in zf.infolist():
                if info.is_dir() or not info.filename.startswith(img_pfx):
                    continue
                rel = info.filename[len(img_pfx):]
                parts = rel.split("/")
                if len(parts) < 2 or parts[0] not in CATS:
                    continue
                cat = parts[0]
                p = Path(rel)
                if p.suffix.lower() not in IMG_EXTS:
                    continue
                stem = p.stem
                dst = out_img_pack / game_id / cat / f"{stem}.webp"
                if dst in seen_dst:
                    continue
                seen_dst.add(dst)
                sl = stem.lower()
                unused = 1 if ((sl not in refs) or re.search(r"(?:unused|cut|test|old|beta|wip|prototype)", sl)) else 0
                raw = None if dst.is_file() else decrypt_rpgmvp(zf.read(info.filename), key)
                jobs.append((raw, None, dst, game_id, cat, unused))

    if termina_apk and termina_apk.is_file():
        queue_zip(termina_apk, "termina")
    if fh1_apk and fh1_apk.is_file():
        queue_zip(fh1_apk, "fh1")
    elif fh1_www and (fh1_www / "img").is_dir():
        refs_f = collect_tokens_dir(fh1_www / "data")
        key_f = None
        sys_p = fh1_www / "data" / "System.json"
        if sys_p.is_file():
            kh = str(json.loads(sys_p.read_text(encoding="utf-8", errors="ignore")).get("encryptionKey") or "").strip()
            if len(kh) == 32:
                key_f = bytes.fromhex(kh)
        for cat in CATS:
            cdir = fh1_www / "img" / cat
            if not cdir.is_dir():
                continue
            for f in sorted(cdir.rglob("*")):
                if not f.is_file() or f.suffix.lower() not in IMG_EXTS:
                    continue
                stem = f.stem
                dst = out_img_pack / "fh1" / cat / f"{stem}.webp"
                if dst in seen_dst:
                    continue
                seen_dst.add(dst)
                sl = stem.lower()
                unused = 1 if ((sl not in refs_f) or re.search(r"(?:unused|cut|test|old|beta|wip|prototype)", sl)) else 0
                raw = None if dst.is_file() else decrypt_rpgmvp(f.read_bytes(), key_f)
                jobs.append((raw, None, dst, "fh1", cat, unused))

    def convert_job(job: tuple[bytes | None, Path | None, Path, str, str, int]):
        raw, src_path, dst, game, cat, unused = job
        stem = dst.stem
        if not dst.is_file():
            try:
                data = raw if raw is not None else src_path.read_bytes()
                with Image.open(io.BytesIO(data)) as im:
                    if im.mode not in ("RGBA", "RGB"):
                        im = im.convert("RGBA")
                    w, h = im.size
                    max_dim = 280 if cat in ("characters", "pictures") else 340
                    if max(w, h) > max_dim:
                        scale = max_dim / float(max(w, h))
                        im = im.resize((max(1, int(round(w * scale))), max(1, int(round(h * scale)))), Image.Resampling.BILINEAR)
                    buf = io.BytesIO()
                    im.save(buf, format="WEBP", quality=72, method=1)
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(buf.getvalue())
            except Exception:
                return None
        return (game, cat, stem, f"img_pack/{game}/{cat}/{stem}.webp", dst.stat().st_size, unused)

    manifest: dict[str, list[dict[str, Any]]] = {"termina": [], "fh1": []}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for res in ex.map(convert_job, jobs):
            if res is None:
                continue
            game, cat, stem, relp, sz, unused = res
            manifest.setdefault(game, []).append({"c": cat, "n": stem, "p": relp, "s": sz, "u": unused})

    for k in manifest:
        manifest[k].sort(key=lambda x: (-x["u"], x["c"], x["n"].lower()))
    manifest_out.parent.mkdir(parents=True, exist_ok=True)
    manifest_out.write_text(json.dumps(manifest, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description="Pack offline WebP sprite bundle from legal F&H1 / Termina copies.")
    ap.add_argument("--termina-apk", type=Path)
    ap.add_argument("--fh1-apk", type=Path)
    ap.add_argument("--fh1-www", type=Path)
    ap.add_argument("--out-img-pack", type=Path, default=Path("out/img_pack"))
    ap.add_argument("--manifest", type=Path, default=Path("out/sprite_manifest.json"))
    args = ap.parse_args()
    mf = pack_all(args.termina_apk, args.fh1_apk, args.fh1_www, args.out_img_pack, args.manifest)
    print({k: len(v) for k, v in mf.items()})


if __name__ == "__main__":
    main()
