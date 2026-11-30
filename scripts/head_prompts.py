#!/usr/bin/env python3
"""A page for generating breed parts in Tripo Studio by hand, one breed at a time (docs/PARTS.md section 1).

    python scripts/head_prompts.py                      # dog heads -> var/head-prompts.html
    python scripts/head_prompts.py --part torso         # any part the breed database has prompts for
    python scripts/head_prompts.py --db data/breeds/dog_pebbles_simple.json --out somewhere.html

Reads the breed database's prompts (`breeds[].prompts.<part>`) and writes one self-contained page: the breeds as an
index in a sidebar, each breed's prompt with a copy button (also split into the prompt and its `--no` list, for a
separate negative-prompt box), the file name to save the model as, and a "happy with it" check and notes per breed.
Checks and notes stay in the browser that opened the page; Export and Import move them to a file and back.
Re-run the script after editing the database: the prompts are read fresh, the checks are kept.
"""
from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def entries(db: dict, part: str) -> list[dict]:
    out = []
    for b in db["breeds"]:
        prompt = (b.get("prompts") or {}).get(part)
        if not prompt:
            continue
        cut = prompt.find(" --no ")
        positive = prompt if cut < 0 else prompt[:cut].rstrip()
        negatives = [n.strip() for n in re.split(r"(?:^|\s)--no\s", prompt[cut:])[1:]] if cut >= 0 else []
        colour = (b.get("preset") or {}).get("colour") or {}
        swatches = [c["hex"] for c in (colour.get("base"), colour.get("secondary")) if c and c.get("hex")]
        out.append({"id": b["id"], "label": b.get("label", b["id"]), "hint": b.get("prompt_hint", ""),
                    "prompt": prompt, "positive": positive, "negative": ", ".join(negatives),
                    "file": f"{b['id']}__{part}", "swatches": swatches,
                    "markings": colour.get("markings") or [], "pattern": colour.get("pattern") or ""})
    return out


def page(species: str, part: str, items: list[dict]) -> str:
    data = json.dumps({"species": species, "part": part, "items": items}).replace("</", "<\\/")
    title = f"{species.capitalize()} {part.replace('_', ' ')}s"
    return TEMPLATE.replace("__TITLE__", html.escape(title)).replace("__DATA__", data)


TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
:root { --bg: #fbf6f1; --panel: #ffffff; --ink: #2a2522; --muted: #7a6f66; --line: #e8ded4; --accent: #e8762b;
  --accent-ink: #ffffff; --done: #2f8a4c; --code: #f6efe8; }
@media (prefers-color-scheme: dark) { :root { --bg: #1b1816; --panel: #262220; --ink: #f2ebe4; --muted: #a89c91;
  --line: #3a3430; --accent: #f08a3c; --done: #5cc47e; --code: #201c1a; } }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink); font: 16px/1.45 system-ui, -apple-system, sans-serif; }
.app { display: grid; grid-template-columns: 280px 1fr; height: 100vh; }
aside { border-right: 1px solid var(--line); background: var(--panel); display: flex; flex-direction: column; min-height: 0; }
.top { padding: 14px 14px 10px; border-bottom: 1px solid var(--line); }
.top h1 { font-size: 17px; margin: 0 0 4px; }
.progress { font-size: 13px; color: var(--muted); margin-bottom: 8px; }
.bar { height: 6px; border-radius: 3px; background: var(--line); overflow: hidden; margin-bottom: 10px; }
.bar > i { display: block; height: 100%; background: var(--done); width: 0; }
input[type=search] { width: 100%; padding: 8px 10px; border-radius: 8px; border: 1px solid var(--line); background: var(--bg); color: inherit; font: inherit; }
.filters { display: flex; gap: 6px; margin-top: 8px; }
.filters button { flex: 1; }
nav { overflow-y: auto; flex: 1; padding: 6px 0; }
nav a { display: flex; align-items: center; gap: 8px; padding: 7px 14px; color: inherit; text-decoration: none; font-size: 14px; }
nav a:hover { background: var(--code); }
nav a[aria-current=true] { background: var(--accent); color: var(--accent-ink); }
nav .dot { width: 16px; height: 16px; flex: none; border-radius: 50%; border: 2px solid var(--line); display: grid; place-items: center; font-size: 11px; }
nav a.done .dot { background: var(--done); border-color: var(--done); color: #fff; }
nav a[aria-current=true] .dot { border-color: var(--accent-ink); }
.tools { padding: 10px 14px; border-top: 1px solid var(--line); display: flex; gap: 6px; }
main { overflow-y: auto; padding: 24px 28px 40px; min-width: 0; }
.wrap { max-width: 860px; margin: 0 auto; }
.crumb { color: var(--muted); font-size: 14px; }
h2 { font-size: 28px; margin: 2px 0 6px; }
.hint { color: var(--muted); margin: 0 0 14px; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 18px; }
.chip { font-size: 13px; padding: 3px 10px; border-radius: 99px; background: var(--code); display: inline-flex; align-items: center; gap: 6px; }
.sw { width: 14px; height: 14px; border-radius: 50%; border: 1px solid var(--line); display: inline-block; }
.card { background: var(--panel); border: 1px solid var(--line); border-radius: 14px; padding: 16px; margin-bottom: 16px; }
.card h3 { margin: 0; font-size: 15px; }
.row { display: flex; align-items: center; gap: 8px; justify-content: space-between; flex-wrap: wrap; margin-bottom: 10px; }
pre { margin: 0; white-space: pre-wrap; word-wrap: break-word; background: var(--code); border-radius: 10px; padding: 12px;
  font: 14px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; max-height: 340px; overflow-y: auto; }
.count { font-size: 12px; color: var(--muted); }
button { font: inherit; font-size: 14px; padding: 7px 12px; border-radius: 8px; border: 1px solid var(--line); background: var(--panel);
  color: inherit; cursor: pointer; }
button:hover { border-color: var(--accent); }
button.primary { background: var(--accent); border-color: var(--accent); color: var(--accent-ink); font-weight: 600; }
button[aria-pressed=true] { background: var(--ink); color: var(--bg); border-color: var(--ink); }
details summary { cursor: pointer; color: var(--muted); font-size: 14px; margin-top: 10px; }
details pre { margin-top: 8px; }
.happy { display: flex; align-items: center; gap: 12px; padding: 14px 16px; border-radius: 14px; border: 2px solid var(--line);
  background: var(--panel); cursor: pointer; font-size: 17px; font-weight: 600; width: 100%; text-align: left; }
.happy .box { width: 26px; height: 26px; border-radius: 7px; border: 2px solid var(--line); display: grid; place-items: center; font-size: 17px; flex: none; }
.happy.on { border-color: var(--done); }
.happy.on .box { background: var(--done); border-color: var(--done); color: #fff; }
textarea { width: 100%; min-height: 70px; margin-top: 10px; padding: 10px; border-radius: 10px; border: 1px solid var(--line);
  background: var(--panel); color: inherit; font: inherit; resize: vertical; }
.nav { display: flex; gap: 8px; margin-top: 16px; flex-wrap: wrap; }
.nav .grow { flex: 1; }
code { font: 14px ui-monospace, Menlo, monospace; background: var(--code); padding: 2px 6px; border-radius: 6px; }
.toast { position: fixed; bottom: 18px; left: 50%; transform: translateX(-50%); background: var(--ink); color: var(--bg);
  padding: 8px 14px; border-radius: 99px; font-size: 14px; opacity: 0; transition: opacity .15s; pointer-events: none; }
.toast.show { opacity: 1; }
.keys { color: var(--muted); font-size: 12px; margin-top: 14px; }
.menu { display: none; }
@media (max-width: 760px) {
  .app { grid-template-columns: 1fr; height: auto; }
  aside { position: fixed; inset: 0 30% 0 0; z-index: 5; transform: translateX(-100%); transition: transform .2s; box-shadow: 0 0 30px #0004; }
  aside.open { transform: none; }
  main { padding: 14px 16px 40px; }
  .menu { display: inline-block; margin-bottom: 10px; }
  h2 { font-size: 23px; }
}
</style></head>
<body>
<div class="app">
  <aside id="side">
    <div class="top">
      <h1>__TITLE__</h1>
      <div class="progress" id="progress"></div>
      <div class="bar"><i id="bar"></i></div>
      <input type="search" id="q" placeholder="Find a breed" aria-label="Find a breed">
      <div class="filters">
        <button data-f="all" aria-pressed="true">All</button><button data-f="todo">To do</button><button data-f="done">Done</button>
      </div>
    </div>
    <nav id="list"></nav>
    <div class="tools"><button id="export">Export checks</button><button id="import">Import</button>
      <input type="file" id="file" accept="application/json" hidden></div>
  </aside>
  <main><div class="wrap" id="main"></div></main>
</div>
<div class="toast" id="toast"></div>
<script id="data" type="application/json">__DATA__</script>
<script>
const D = JSON.parse(document.getElementById('data').textContent);
const KEY = `petpop-prompts:${D.species}:${D.part}`;
let S = { done: {}, notes: {}, current: D.items[0] && D.items[0].id };
try { Object.assign(S, JSON.parse(localStorage.getItem(KEY) || '{}')); } catch (e) {}
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) {} };
let filter = 'all';
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const idx = () => Math.max(0, D.items.findIndex((x) => x.id === S.current));

function toast(t) { const el = $('toast'); el.textContent = t; el.classList.add('show'); clearTimeout(toast.t); toast.t = setTimeout(() => el.classList.remove('show'), 1300); }
async function copy(text, what) {
  try { await navigator.clipboard.writeText(text); }
  catch (e) { const ta = document.createElement('textarea'); ta.value = text; document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove(); }
  toast(`${what} copied`);
}

function renderList() {
  const q = $('q').value.trim().toLowerCase();
  const n = D.items.filter((x) => S.done[x.id]).length;
  $('progress').textContent = `${n} of ${D.items.length} done`;
  $('bar').style.width = `${(100 * n) / Math.max(1, D.items.length)}%`;
  $('list').innerHTML = D.items.map((x, i) => {
    const hide = (q && !(x.label + ' ' + x.id).toLowerCase().includes(q)) || (filter === 'todo' && S.done[x.id]) || (filter === 'done' && !S.done[x.id]);
    return hide ? '' : `<a href="#${x.id}" data-id="${x.id}" class="${S.done[x.id] ? 'done' : ''}" aria-current="${x.id === S.current}">` +
      `<span class="dot">${S.done[x.id] ? '&#10003;' : ''}</span><span>${i + 1}. ${esc(x.label)}</span></a>`;
  }).join('');
  const cur = $('list').querySelector('[aria-current=true]');
  if (cur) cur.scrollIntoView({ block: 'nearest' });
}

function renderMain() {
  const i = idx(), x = D.items[i];
  if (!x) { $('main').innerHTML = '<p>No prompts for this part in the breed database.</p>'; return; }
  const on = !!S.done[x.id];
  const chips = [...x.swatches.map((h) => `<span class="chip"><span class="sw" style="background:${h}"></span>${h}</span>`),
    x.pattern && `<span class="chip">pattern: ${esc(x.pattern.replace(/_/g, ' '))}</span>`,
    ...x.markings.map((m) => `<span class="chip">${esc(m.replace(/_/g, ' '))}</span>`)].filter(Boolean).join('');
  $('main').innerHTML = `
    <button class="menu" id="menu">&#9776; Breeds</button>
    <div class="crumb">${i + 1} of ${D.items.length} &middot; <code>${esc(x.id)}</code></div>
    <h2>${esc(x.label)}</h2>
    <p class="hint">${esc(x.hint)}</p>
    <div class="chips">${chips}</div>
    <div class="card">
      <div class="row"><h3>Prompt</h3><span class="count">${x.prompt.length} characters</span>
        <button class="primary" id="cp">Copy prompt</button></div>
      <pre id="prompt">${esc(x.prompt)}</pre>
      <details><summary>Split: the prompt and its negative prompt, for separate boxes</summary>
        <div class="row" style="margin-top:10px"><h3>Prompt without the --no list</h3><span class="count">${x.positive.length} characters</span><button id="cpp">Copy</button></div>
        <pre>${esc(x.positive)}</pre>
        <div class="row" style="margin-top:10px"><h3>Negative prompt</h3><button id="cpn">Copy</button></div>
        <pre>${esc(x.negative)}</pre>
      </details>
    </div>
    <div class="card">
      <div class="row"><h3>Save the model as</h3><button id="cpf">Copy name</button></div>
      <p style="margin:0"><code>${esc(x.file)}.glb</code> or <code>${esc(x.file)}.obj</code> (with its .mtl and textures), for Studio's Parts upload</p>
    </div>
    <button class="happy ${on ? 'on' : ''}" id="happy" aria-pressed="${on}"><span class="box">${on ? '&#10003;' : ''}</span>
      ${on ? 'Happy with this one' : 'Mark as happy with it'}</button>
    <textarea id="notes" placeholder="Notes (seed, which image, what to redo)">${esc(S.notes[x.id] || '')}</textarea>
    <div class="nav">
      <button id="prev" ${i === 0 ? 'disabled' : ''}>&larr; Previous</button>
      <span class="grow"></span>
      <button id="todo">Next to do</button>
      <button class="primary" id="next" ${i === D.items.length - 1 ? 'disabled' : ''}>Next &rarr;</button>
    </div>
    <div class="keys">Keys: &larr; &rarr; previous and next &middot; C copy the prompt &middot; H happy &middot; N next to do</div>`;
  $('cp').onclick = () => copy(x.prompt, 'Prompt');
  $('cpp').onclick = () => copy(x.positive, 'Prompt');
  $('cpn').onclick = () => copy(x.negative, 'Negative prompt');
  $('cpf').onclick = () => copy(x.file, 'File name');
  $('happy').onclick = toggle;
  $('notes').oninput = (e) => { S.notes[x.id] = e.target.value; save(); };
  $('prev').onclick = () => go(i - 1);
  $('next').onclick = () => go(i + 1);
  $('todo').onclick = nextTodo;
  $('menu').onclick = () => $('side').classList.toggle('open');
}

function go(i) {
  const x = D.items[Math.min(Math.max(i, 0), D.items.length - 1)];
  if (!x) return;
  S.current = x.id; save();
  if (location.hash !== '#' + x.id) history.replaceState(null, '', '#' + x.id);
  $('side').classList.remove('open');
  renderList(); renderMain(); document.querySelector('main').scrollTop = 0;
}
function toggle() { const x = D.items[idx()]; S.done[x.id] = !S.done[x.id]; if (!S.done[x.id]) delete S.done[x.id]; save(); renderList(); renderMain(); }
function nextTodo() {
  const i = idx(), n = D.items.length;
  for (let k = 1; k <= n; k++) { const j = (i + k) % n; if (!S.done[D.items[j].id]) return go(j); }
  toast('Every breed is done');
}

$('list').addEventListener('click', (e) => { const a = e.target.closest('a[data-id]'); if (!a) return; e.preventDefault(); go(D.items.findIndex((x) => x.id === a.dataset.id)); });
$('q').addEventListener('input', renderList);
document.querySelectorAll('[data-f]').forEach((b) => b.addEventListener('click', () => {
  filter = b.dataset.f; document.querySelectorAll('[data-f]').forEach((x) => x.setAttribute('aria-pressed', String(x === b))); renderList();
}));
$('export').onclick = () => {
  const blob = new Blob([JSON.stringify({ species: D.species, part: D.part, done: Object.keys(S.done), notes: S.notes }, null, 1)], { type: 'application/json' });
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `${D.species}-${D.part}-checks.json`; a.click();
};
$('import').onclick = () => $('file').click();
$('file').onchange = async (e) => {
  try {
    const f = JSON.parse(await e.target.files[0].text());
    S.done = Object.fromEntries((f.done || []).map((id) => [id, true])); S.notes = f.notes || {}; save(); renderList(); renderMain(); toast('Checks imported');
  } catch (err) { toast('Not a checks file'); }
};
document.addEventListener('keydown', (e) => {
  if (e.target.matches('input, textarea') || e.metaKey || e.ctrlKey || e.altKey) return;
  if (e.key === 'ArrowRight') go(idx() + 1);
  else if (e.key === 'ArrowLeft') go(idx() - 1);
  else if (e.key === 'c') copy(D.items[idx()].prompt, 'Prompt');
  else if (e.key === 'h') toggle();
  else if (e.key === 'n') nextTodo();
});
const fromHash = D.items.findIndex((x) => '#' + x.id === location.hash);
go(fromHash >= 0 ? fromHash : idx());
</script>
</body></html>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db", type=Path, default=ROOT / "data/breeds/dog_pebbles_simple.json")
    ap.add_argument("--part", default="head", help="head, torso, fore_leg, hind_leg, hind_leg_sitting or tail")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    db = json.loads(a.db.read_text())
    items = entries(db, a.part)
    out = a.out or ROOT / "var" / f"{a.part.replace('_', '-')}-prompts.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page(db.get("species", "dog"), a.part, items))
    print(f"{out}: {len(items)} breeds with a {a.part} prompt")


if __name__ == "__main__":
    main()
