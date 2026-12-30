#!/usr/bin/env python3
"""
sprite_stream_server.py — Zero-dependency HTTP server streaming real RPG Maker MV
sprites straight out of legal APK/www copies (<20 MB RAM footprint).
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import re
import threading
import urllib.parse
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

IMG_EXTS = (".png", ".jpg", ".jpeg", ".webp")
KW_UNUSED = re.compile(
    r"(?:^|[_\-\s\.])(?:unused|test|debug|beta|old|temp|placeholder|backup|copy|wip|cut|prototype)(?:$|[_\-\s\.])",
    re.I,
)


def create_server(
    termina_apk: Path | None,
    fh1_img: Path | None,
    static_html: Path | None,
    host: str = "127.0.0.1",
    port: int = 8777,
) -> ThreadingHTTPServer:
    zip_lock = threading.Lock()
    termina_zf = zipfile.ZipFile(termina_apk, "r") if (termina_apk and termina_apk.is_file()) else None
    sprite_index: dict[str, dict[str, list[dict]]] = {"termina": {}, "fh1": {}}

    if termina_zf:
        prefix = "assets/www/img/"
        idx: dict[str, list[dict]] = {}
        for info in termina_zf.infolist():
            name = info.filename
            if not name.startswith(prefix) or not name.lower().endswith(IMG_EXTS):
                continue
            rel = name[len(prefix):]
            if "/" not in rel:
                continue
            cat, rest = rel.split("/", 1)
            idx.setdefault(cat, []).append({
                "p": rel, "n": Path(rest).name, "c": cat, "s": info.file_size,
                "u": 1 if KW_UNUSED.search(rest) else 0,
            })
        for cat in idx:
            idx[cat].sort(key=lambda x: (-x["u"], x["n"].lower()))
        sprite_index["termina"] = idx

    if fh1_img and fh1_img.is_dir():
        idx2: dict[str, list[dict]] = {}
        for cat_dir in fh1_img.iterdir():
            if not cat_dir.is_dir():
                continue
            items = [
                {
                    "p": p.relative_to(fh1_img).as_posix(),
                    "n": p.name,
                    "c": cat_dir.name,
                    "s": p.stat().st_size,
                    "u": 1 if KW_UNUSED.search(p.relative_to(fh1_img).as_posix()) else 0,
                }
                for p in cat_dir.rglob("*")
                if p.is_file() and p.name.lower().endswith(IMG_EXTS)
            ]
            if items:
                items.sort(key=lambda x: (-x["u"], x["n"].lower()))
                idx2[cat_dir.name] = items
        sprite_index["fh1"] = idx2

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:
            pass

        def send_json(self, obj: dict, code: int = 200) -> None:
            body = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            if path in ("/", "/index.html"):
                if not static_html or not static_html.is_file():
                    self.send_error(404, "index.html missing")
                    return
                data = static_html.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

            if path == "/api/sprite_cats":
                qs = urllib.parse.parse_qs(parsed.query)
                game = qs.get("game", ["termina"])[0]
                idx = sprite_index.get(game, {})
                cats = sorted(
                    [{"cat": k, "total": len(v), "unused": sum(x["u"] for x in v)} for k, v in idx.items()],
                    key=lambda x: -x["total"],
                )
                self.send_json({"game": game, "cats": cats})
                return

            if path == "/api/sprites":
                qs = urllib.parse.parse_qs(parsed.query)
                game = qs.get("game", ["termina"])[0]
                cat = qs.get("cat", ["enemies"])[0]
                q = qs.get("q", [""])[0].strip().lower()
                unused = qs.get("unused", ["0"])[0] == "1"
                offset = int(qs.get("offset", ["0"])[0] or 0)
                limit = min(int(qs.get("limit", ["50"])[0] or 50), 120)
                idx = sprite_index.get(game, {})
                pool = sorted(
                    [x for arr in idx.values() for x in arr],
                    key=lambda x: (-x["u"], x["c"], x["n"].lower()),
                ) if cat == "all" else idx.get(cat, [])
                if unused:
                    pool = [x for x in pool if x["u"]]
                if q:
                    pool = [x for x in pool if q in x["n"].lower() or q in x["p"].lower()]
                self.send_json({"game": game, "cat": cat, "total": len(pool), "offset": offset, "items": pool[offset:offset + limit]})
                return

            if path.startswith("/sprite/"):
                rest = urllib.parse.unquote(path[len("/sprite/"):])
                if "/" not in rest:
                    self.send_error(400)
                    return
                game, rel = rest.split("/", 1)
                if ".." in rel.split("/") or rel.startswith("/"):
                    self.send_error(403)
                    return
                ctype = mimetypes.guess_type(rel)[0] or "image/png"
                if game == "termina" and termina_zf:
                    try:
                        with zip_lock:
                            data = termina_zf.read("assets/www/img/" + rel)
                    except KeyError:
                        self.send_error(404)
                        return
                elif game == "fh1" and fh1_img:
                    fp = (fh1_img / rel).resolve()
                    if not str(fp).startswith(str(fh1_img.resolve())) or not fp.is_file():
                        self.send_error(404)
                        return
                    data = fp.read_bytes()
                else:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

            self.send_error(404)

    return ThreadingHTTPServer((host, port), Handler)


def main() -> None:
    ap = argparse.ArgumentParser(description="Lightweight RPG Maker MV sprite streaming server (<20 MB RAM).")
    ap.add_argument("--termina-apk", type=Path)
    ap.add_argument("--fh1-www", type=Path)
    ap.add_argument("--html", type=Path)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8777)
    args = ap.parse_args()
    fh1_img = (args.fh1_www / "img") if args.fh1_www else None
    srv = create_server(args.termina_apk, fh1_img, args.html, host=args.host, port=args.port)
    print(f"[OK] Funger Dataminer server listening on http://{args.host}:{args.port}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
