#!/usr/bin/env python3
"""
build_dataminer_html.py — Standalone Offline Dual-Game Explorer + Save Editor Generator (MIT)
Generates an Android-WebView-safe HTML explorer with embedded JSON payload,
optional offline WebP sprite manifest, 48-card DOM pagination, enemy sprite thumbnails,
and a built-in RPG Maker MV (.rpgsave LZString) Save Editor.
Requires your own legally purchased RPG Maker MV copy (APK or www/ folder).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path
from typing import Any

KW_UNUSED = re.compile(
    r"^(?:/{3,}|UNUSED\b|TEST\b|DEBUG\b|CUT\b|TEMP\b|BETA\b|COPY\b)"
    r"|(?:^|[_\-\s])(?:test|debug|unused|placeholder|wip|prototype|cut)(?:$|[_\-\s\.])"
    r"|\?\?\?",
    re.I,
)
KW_MAP = re.compile(
    r"(?:^|[_\-\s])(?:test|debug|unused|copy|beta|cut|temp|hexen|backroom\w*|dev|void|ending|old|pocketcat|otherside|island|hall)(?:$|[_\-\s])",
    re.I,
)
KW_STORY = re.compile(
    r"(?:ending|meta|logic|rher|sulfur|gro-?goroth|sylvian|vinushka|alll?-?mer|hexen|tormented|affinity|moonscorch|telectro|mahabre|le'?garde|crow\s*mauler|pocketcat|chambara|valteil|nilvan|nas'?hrah|hard_mode|maso|fear|salaryman|lieutenant)",
    re.I,
)


def safe_loads(raw: bytes) -> Any:
    try:
        return json.loads(raw.decode("utf-8-sig"))
    except Exception:
        return json.loads(raw.decode("utf-8", errors="replace"))


def clean_list(arr: Any, kind: str) -> list[dict[str, Any]]:
    out = []
    if not isinstance(arr, list):
        return out
    for item in arr:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        desc = str(item.get("description") or "").replace("\n", " ").strip()
        unused = bool(KW_UNUSED.search(name) or KW_UNUSED.search(desc))
        rec: dict[str, Any] = {"id": item.get("id"), "name": name, "kind": kind, "desc": desc[:140]}
        bn = str(item.get("battlerName") or "").strip()
        if bn:
            rec["bn"] = bn
        if unused:
            rec["u"] = 1
        out.append(rec)
    return out


def extract_hexen(mdata: dict[str, Any], switches: list[str], variables: list[str]) -> list[dict[str, Any]]:
    nodes = []
    for ev in mdata.get("events", []) or []:
        if not isinstance(ev, dict):
            continue
        name = str(ev.get("name") or "").strip()
        if not name or re.match(r"^EV\d+$", name):
            continue
        conds = []
        for p in ev.get("pages", []) or []:
            c = p.get("conditions", {}) or {}
            if c.get("switch1Valid"):
                sid = c["switch1Id"]
                sn = switches[sid] if sid < len(switches) else ""
                conds.append(f"SW{sid}" + (f" ({sn})" if sn else ""))
            if c.get("switch2Valid"):
                sid = c["switch2Id"]
                sn = switches[sid] if sid < len(switches) else ""
                conds.append(f"SW{sid}" + (f" ({sn})" if sn else ""))
            if c.get("variableValid"):
                vid = c["variableId"]
                vn = variables[vid] if vid < len(variables) else ""
                conds.append(f"V{vid}>={c.get('variableValue', 1)}" + (f" ({vn})" if vn else ""))
        seen = list(dict.fromkeys(conds))
        is_unused = bool(KW_UNUSED.search(name))
        is_ngp = any("ENDING_" in x for x in seen)
        nodes.append({
            "ev": ev.get("id"),
            "name": name,
            "x": ev.get("x"),
            "y": ev.get("y"),
            "conds": seen[:6],
            "ngp": 1 if is_ngp else 0,
            "u": 1 if is_unused else 0,
        })
    nodes.sort(key=lambda n: (-n["ngp"], -n["u"], n["name"].lower()))
    return nodes


def extract_game(rj, game_id: str, label: str, source: str, sprites: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    sysd = rj("data/System.json") or {}
    switches = sysd.get("switches") or []
    variables = sysd.get("variables") or []
    items = clean_list(rj("data/Items.json"), "Item")
    weapons = clean_list(rj("data/Weapons.json"), "Weapon")
    armors = clean_list(rj("data/Armors.json"), "Armor")
    skills = clean_list(rj("data/Skills.json"), "Skill")
    enemies = clean_list(rj("data/Enemies.json"), "Enemy")
    maps = []
    for m in rj("data/MapInfos.json") or []:
        if not isinstance(m, dict):
            continue
        mn = str(m.get("name") or "").strip()
        if not mn:
            continue
        secret = 1 if (KW_MAP.search(mn) or KW_UNUSED.search(mn)) else 0
        maps.append({"id": m.get("id"), "name": mn, "parent": m.get("parentId", 0), "s": secret})

    sw_list = [
        {"id": i, "name": str(s).strip(), "k": 1 if KW_STORY.search(str(s)) or KW_UNUSED.search(str(s)) else 0}
        for i, s in enumerate(switches)
        if s and str(s).strip()
    ]
    var_list = [
        {"id": i, "name": str(v).strip(), "k": 1 if KW_STORY.search(str(v)) or KW_UNUSED.search(str(v)) else 0}
        for i, v in enumerate(variables)
        if v and str(v).strip()
    ]

    hexen = []
    for m in maps:
        if m["name"].lower() == "hexen":
            mdata = rj(f"data/Map{int(m['id']):03d}.json") or {}
            if isinstance(mdata, dict):
                hexen = extract_hexen(mdata, switches, variables)
            break

    cut = [x for x in (items + weapons + armors + skills + enemies) if x.get("u")]
    sp = sprites or []
    return {
        "id": game_id,
        "label": label,
        "title": sysd.get("gameTitle", label),
        "source": source,
        "stats": {
            "maps": len(maps),
            "secret_maps": sum(m["s"] for m in maps),
            "skills": len(skills),
            "items": len(items) + len(weapons) + len(armors),
            "enemies": len(enemies),
            "switches": len(sw_list),
            "variables": len(var_list),
            "cut": len(cut),
            "hexen": len(hexen),
            "sprites": len(sp),
            "unused_sprites": sum(1 for x in sp if x.get("u")),
        },
        "cut": cut,
        "hexen": hexen,
        "maps": maps,
        "skills": skills,
        "gear": items + weapons + armors,
        "enemies": enemies,
        "switches": sw_list,
        "variables": var_list,
        "sprites": sp,
    }


def read_apk_game(apk_path: Path, game_id: str, label: str, sprites: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    with zipfile.ZipFile(apk_path, "r") as zf:
        names = set(zf.namelist())
        prefix = "assets/www/" if "assets/www/data/System.json" in names else "www/"

        def rj(rel: str) -> Any:
            full = prefix + rel
            if full not in names:
                return {} if rel.endswith("System.json") else []
            return safe_loads(zf.read(full))

        return extract_game(rj, game_id, label, apk_path.name, sprites=sprites)


def read_dir_game(www_dir: Path, game_id: str, label: str, sprites: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    def rj(rel: str) -> Any:
        p = www_dir / rel
        if not p.is_file():
            return {} if rel.endswith("System.json") else []
        return safe_loads(p.read_bytes())

    return extract_game(rj, game_id, label, www_dir.parent.name, sprites=sprites)


def load_lz_string() -> str:
    lz = Path(__file__).resolve().parent / "lz_string_min.js"
    return lz.read_text(encoding="utf-8") if lz.is_file() else ""


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<title>Funger Dataminer & Save Editor</title>
<style>
:root{--bg:#0d0b0a;--card:#171312;--card2:#211a18;--bd:#3a2c26;--gold:#c9a66b;--red:#9e2a2b;--txt:#ece3d6;--mut:#a69586;--ngp:#b57edc}
*{box-sizing:border-box}html,body{margin:0;padding:0;background:var(--bg);color:var(--txt);font-family:Georgia,serif;overflow-y:auto;-webkit-overflow-scrolling:touch;touch-action:pan-y}
header{position:sticky;top:0;z-index:20;background:rgba(13,11,10,.96);border-bottom:1px solid var(--bd);padding:10px 12px 8px}
.top{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px}
h1{font-size:16px;margin:0;color:var(--gold)}
.gsel{display:flex;gap:4px}
.gbtn,.tab,.chip,.cp,#more,.btn{background:var(--card);border:1px solid var(--bd);color:var(--txt);padding:6px 10px;border-radius:7px;font-family:system-ui,sans-serif;font-size:12px}
.gbtn.on{background:var(--red);border-color:#c94c4c;color:#fff}.tab.on,.btn.gold{background:var(--gold);color:#14100d;font-weight:700}
.sbox{display:flex;gap:6px}#q{flex:1;background:var(--card2);border:1px solid var(--bd);color:var(--txt);padding:8px 10px;border-radius:8px}
.tabs,.scats{display:flex;gap:5px;overflow-x:auto;padding:8px 0 2px}.filters{display:flex;justify-content:space-between;padding:6px 12px;font-size:12px;color:var(--mut)}
main,.se-wrap{padding:8px 10px 70px;display:flex;flex-direction:column;gap:7px}
.sgrid{display:grid;grid-template-columns:repeat(3,1fr);gap:7px;padding:6px 10px 24px}
.card{background:var(--card);border:1px solid var(--bd);border-radius:9px;padding:9px 11px;display:flex;justify-content:space-between;gap:8px}
.cleft{display:flex;gap:10px;align-items:flex-start;min-width:0;flex:1}
.cthumb{width:54px;height:54px;flex-shrink:0;border-radius:6px;border:1px solid var(--bd);background:#1b1513;display:flex;align-items:center;justify-content:center;overflow:hidden}
.cthumb img{max-width:100%;max-height:100%;object-fit:contain;image-rendering:pixelated}
.scard{background:var(--card);border:1px solid var(--bd);border-radius:8px;overflow:hidden}
.sthumb{aspect-ratio:1/1;background:#1c1715;display:flex;align-items:center;justify-content:center}.sthumb img{max-width:100%;max-height:100%;object-fit:contain}
.se-box{background:var(--card);border:1px solid var(--bd);border-radius:10px;padding:10px}.se-ta,.se-inp{width:100%;background:var(--card2);border:1px solid var(--bd);color:var(--txt);border-radius:6px;padding:6px;font-family:monospace;font-size:12px}
.cmeta{font-family:monospace;font-size:11px;color:var(--gold)}#more{margin:10px auto;display:block;border-color:var(--gold);color:var(--gold)}
</style>
</head>
<body>
<header>
  <div class="top"><h1>FUNGER DATAMINER &amp; SAVE EDITOR</h1><div class="gsel" id="gsel"></div></div>
  <div class="sbox"><input id="q" type="search" placeholder="Search sprite, ID, name, switch, variable..."><button class="chip" id="clr">Clear</button></div>
  <div class="tabs" id="tabs"></div>
</header>
<div class="filters"><span id="cnt">0</span><button class="chip" id="onlyKey">Key / Cut Only</button></div>
<div class="scats" id="scats" style="display:none"></div>
<main id="list"></main>
<div class="sgrid" id="sgrid" style="display:none"></div>
<div class="se-wrap" id="seditor" style="display:none"></div>
<button id="more" style="display:none">Next Page</button>
<script>
__LZSTRING_JS__
const DB = __DATA_JSON__;
const TABS = [
  {id:'sprites',label:'Sprites'},{id:'save',label:'Save Editor'},
  {id:'cut',label:'Cut / Unused'},{id:'hexen',label:'Hexen & NG+'},{id:'maps',label:'Maps'},
  {id:'skills',label:'Skills'},{id:'gear',label:'Items / Gear'},{id:'enemies',label:'Enemies'},
  {id:'switches',label:'Switches'},{id:'variables',label:'Variables'}
];
let state = {game: DB.games[0].id, tab: (DB.games[0].sprites && DB.games[0].sprites.length) ? 'sprites' : 'cut', q: '', onlyKey: false, page: 0, pageSize: 48, scat: 'all', sv: {obj: null, kind: 'save'}};
const curGame = () => DB.games.find(g => g.id === state.game) || DB.games[0];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const spriteSrc = (gId, rel) => (rel && rel.startsWith('img_pack/')) ? './' + rel : `/sprite/${encodeURIComponent(gId)}/${String(rel||'').split('/').map(encodeURIComponent).join('/')}`;
function getRows(){
  const g = curGame(), q = state.q.trim().toLowerCase(), arr = g[state.tab] || [];
  return arr.filter(r => {
    if (state.onlyKey) {
      if (state.tab === 'maps' && !r.s) return false;
      if ((state.tab === 'switches' || state.tab === 'variables') && !r.k) return false;
      if (state.tab === 'hexen' && !r.ngp && !r.u && !r.conds.length) return false;
      if ((state.tab === 'skills' || state.tab === 'gear' || state.tab === 'enemies') && !r.u) return false;
    }
    if (!q) return true;
    return `${r.id ?? r.ev ?? ''} ${r.name ?? ''} ${r.kind ?? ''} ${r.desc ?? ''} ${(r.conds||[]).join(' ')}`.toLowerCase().includes(q);
  });
}
function renderSprites(){
  const g = curGame(), q = state.q.trim().toLowerCase();
  const rows = (g.sprites || []).filter(s => (state.scat === 'all' || s.c === state.scat) && (!state.onlyKey || s.u) && (!q || `${s.c} ${s.n}`.toLowerCase().includes(q)));
  const pages = Math.max(1, Math.ceil(rows.length / state.pageSize));
  state.page = Math.max(0, Math.min(pages - 1, state.page));
  const slice = rows.slice(state.page * state.pageSize, (state.page + 1) * state.pageSize);
  document.getElementById('cnt').textContent = `${rows.length} sprites · Page ${state.page + 1}/${pages}`;
  document.getElementById('sgrid').innerHTML = slice.map(s => `<div class="scard"><div class="sthumb"><img loading="lazy" src="${esc(spriteSrc(g.id, s.p))}" alt="${esc(s.n)}"></div><div>${esc(s.n)}</div></div>`).join('') || '<div>No offline sprites packed.</div>';
  const more = document.getElementById('more');
  more.style.display = pages > 1 ? 'block' : 'none';
  more.textContent = (state.page + 1 < pages) ? `Next Page (${state.page + 2}/${pages})` : `Back to Page 1/${pages}`;
}
function renderSaveEditor(){
  const se = document.getElementById('seditor'), o = state.sv.obj;
  document.getElementById('cnt').textContent = 'RPG Maker MV Save Editor (.rpgsave)';
  document.getElementById('more').style.display = 'none';
  const outB64 = o ? LZString.compressToBase64(JSON.stringify(o)) : '';
  se.innerHTML = `<div class="se-box"><textarea id="se-in" class="se-ta" placeholder="Paste .rpgsave Base64 or JSON..."></textarea>
    <div style="margin-top:6px"><button class="btn gold" id="se-load">Decompress</button> <input id="se-file" type="file" accept=".rpgsave,.json,.txt"></div></div>` +
    (o ? `<div class="se-box"><label>Gold</label><input id="se-gold" class="se-inp" type="number" value="${Number((o.party&&o.party._gold)||0)}">
    <textarea class="se-ta" readonly style="margin-top:6px">${esc(outB64)}</textarea></div>` : '');
  document.getElementById('se-load').onclick = () => {
    const raw = document.getElementById('se-in').value.trim();
    const txt = raw.startsWith('{') ? raw : LZString.decompressFromBase64(raw);
    state.sv.obj = JSON.parse(txt); renderSaveEditor();
  };
  const fi = document.getElementById('se-file');
  if (fi) fi.onchange = e => { const f = e.target.files[0]; if (!f) return; const r = new FileReader(); r.onload = () => { document.getElementById('se-in').value = r.result; document.getElementById('se-load').click(); }; r.readAsText(f); };
  const gd = document.getElementById('se-gold');
  if (gd) gd.onchange = () => { o.party = o.party || {}; o.party._gold = Number(gd.value)||0; renderSaveEditor(); };
}
function render(){
  document.getElementById('gsel').innerHTML = DB.games.map(g => `<button class="gbtn ${g.id===state.game?'on':''}" data-g="${g.id}">${esc(g.label)}</button>`).join('');
  document.querySelectorAll('#gsel button').forEach(b => b.onclick = () => { state.game = b.dataset.g; state.page = 0; render(); });
  document.getElementById('tabs').innerHTML = TABS.map(t => `<button class="tab ${t.id===state.tab?'on':''}" data-t="${t.id}">${t.label}</button>`).join('');
  document.querySelectorAll('#tabs button').forEach(b => b.onclick = () => { state.tab = b.dataset.t; state.page = 0; render(); });
  const isSp = state.tab === 'sprites', isSv = state.tab === 'save';
  document.getElementById('list').style.display = (!isSp && !isSv) ? 'flex' : 'none';
  document.getElementById('sgrid').style.display = isSp ? 'grid' : 'none';
  document.getElementById('seditor').style.display = isSv ? 'flex' : 'none';
  if (isSp) return renderSprites();
  if (isSv) return renderSaveEditor();
  const g = curGame(), rows = getRows(), pages = Math.max(1, Math.ceil(rows.length / state.pageSize));
  state.page = Math.max(0, Math.min(pages - 1, state.page));
  const slice = rows.slice(state.page * state.pageSize, (state.page + 1) * state.pageSize);
  document.getElementById('cnt').textContent = `${rows.length} results · Page ${state.page + 1}/${pages} (${slice.length} rows)`;
  document.getElementById('list').innerHTML = slice.map(r => {
    const sp = (state.tab==='enemies' && r.bn && g.sprites) ? g.sprites.find(x => x.c==='enemies' && x.n.toLowerCase()===r.bn.toLowerCase()) : null;
    return `<div class="card"><div class="cleft">${sp?`<div class="cthumb"><img loading="lazy" src="${esc(spriteSrc(g.id, sp.p))}"></div>`:''}<div><div><b>${esc(r.name)}</b></div><div class="cmeta">#${r.id ?? r.ev ?? '?'} ${esc(r.kind || '')}</div><div>${esc(r.desc || (r.conds||[]).join(', '))}</div></div></div></div>`;
  }).join('');
  const more = document.getElementById('more');
  more.style.display = pages > 1 ? 'block' : 'none';
  more.textContent = (state.page + 1 < pages) ? `Next Page (${state.page + 2}/${pages})` : `Back to Page 1/${pages}`;
}
document.getElementById('q').addEventListener('input', e => { state.q = e.target.value; state.page = 0; render(); });
document.getElementById('clr').onclick = () => { document.getElementById('q').value = ''; state.q = ''; state.page = 0; render(); };
document.getElementById('onlyKey').onclick = () => { state.onlyKey = !state.onlyKey; state.page = 0; render(); };
document.getElementById('more').onclick = () => {
  const rows = state.tab==='sprites' ? (curGame().sprites||[]) : getRows(), pages = Math.max(1, Math.ceil(rows.length / state.pageSize));
  state.page = (state.page + 1 < pages) ? state.page + 1 : 0; render(); window.scrollTo(0, 0);
};
render();
</script>
</body>
</html>"""


def build_explorer_html(games: list[dict[str, Any]], out_html: Path) -> Path:
    out_html.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"games": games}, ensure_ascii=False, separators=(",", ":"))
    html = HTML_TEMPLATE.replace("__LZSTRING_JS__", load_lz_string()).replace("__DATA_JSON__", payload)
    out_html.write_text(html, encoding="utf-8")
    return out_html


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Build offline RPG Maker MV datamine + Save Editor HTML explorer.")
    ap.add_argument("--termina-apk", type=Path, help="Path to user's legal Termina APK")
    ap.add_argument("--fh1-apk", type=Path, help="Path to user's legal F&H1 APK")
    ap.add_argument("--fh1-www", type=Path, help="Path to user's legal F&H1 PC www/ folder")
    ap.add_argument("--sprite-manifest", type=Path, help="Optional sprite_manifest.json from pack_webp_sprites.py")
    ap.add_argument("-o", "--out", type=Path, default=Path("out/index.html"), help="Output HTML path")
    args = ap.parse_args(argv)

    mf: dict[str, list[dict[str, Any]]] = {}
    if args.sprite_manifest and args.sprite_manifest.is_file():
        mf = json.loads(args.sprite_manifest.read_text(encoding="utf-8"))

    games: list[dict[str, Any]] = []
    if args.termina_apk and args.termina_apk.is_file():
        games.append(read_apk_game(args.termina_apk, "termina", "F&H2: Termina", sprites=mf.get("termina", [])))
    if args.fh1_apk and args.fh1_apk.is_file():
        games.append(read_apk_game(args.fh1_apk, "fh1", "Fear & Hunger 1", sprites=mf.get("fh1", [])))
    elif args.fh1_www and (args.fh1_www / "data" / "System.json").is_file():
        games.append(read_dir_game(args.fh1_www, "fh1", "Fear & Hunger 1", sprites=mf.get("fh1", [])))

    if not games:
        sys.exit("No legal APK or www/ input provided.")
    out = build_explorer_html(games, args.out)
    print(f"[OK] Generated {out} ({out.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
