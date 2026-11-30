#!/usr/bin/env python3
"""A page for generating breed parts in Tripo Studio by hand, one breed and part at a time (docs/PARTS.md section 1).

    python scripts/part_prompts.py                     # -> var/part-prompts.html, opening on the heads
    python scripts/part_prompts.py --part torso        # opening on another part
    python scripts/part_prompts.py --db data/breeds/dog_pebbles_simple.json --out var/part-prompts-pebbles.html

Reads every prompt in the breed database (`breeds[].prompts.<part>`; by default the anatomy-first one, decision 141)
and writes one self-contained page: a part
picker; the breeds as an index in a sidebar with a column per part, ticked when done; each breed's prompt for the
chosen part with a copy button (also split into the prompt and its `--no` list, for a separate negative-prompt box);
the file name to save the model as (a head is the breed's own; torsos, legs and tails are the shared library's
variants, decision 130, so the page names the variant and the breeds that share it); and a "happy with it" check and
notes per breed and part. Checks and notes stay in the browser that opened the page; Export and Import move them to a
file and back, and are kept per database, so ticks on one set of prompts never show as done on another. Re-run the
script after editing the database: the prompts are read fresh, the checks are kept.
"""
from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# The breed database's part names, in the order a figure is built, with short column headings for the index.
PARTS = {"head": "Head", "torso": "Torso", "fore_leg": "Front leg", "hind_leg": "Hind leg", "hind_leg_sitting": "Sitting leg",
         "tail": "Tail"}
SHORT = {"head": "Hd", "torso": "To", "fore_leg": "Fr", "hind_leg": "Hi", "hind_leg_sitting": "Si", "tail": "Ta"}


def split(prompt: str) -> tuple[str, str]:
    """The prompt without its `--no` list, and that list as a negative prompt."""
    cut = prompt.find(" --no ")
    if cut < 0:
        return prompt, ""
    return prompt[:cut].rstrip(), ", ".join(n.strip() for n in re.split(r"(?:^|\s)--no\s", prompt[cut:])[1:])


def data(db: dict) -> dict:
    parts = [p for p in PARTS if any(p in (b.get("prompts") or {}) for b in db["breeds"])]
    parts += sorted({p for b in db["breeds"] for p in (b.get("prompts") or {})} - set(parts))
    breeds = []
    for b in db["breeds"]:
        colour = (b.get("preset") or {}).get("colour") or {}
        prompts = {}
        for part, prompt in (b.get("prompts") or {}).items():
            positive, negative = split(prompt)
            variant = (b.get("part_types") or {}).get(part)
            # a head is the breed's own; the other parts are the shared library's variants (decision 130)
            file = f"{b['id']}__{part}" if part == "head" or not variant else f"shared__{part}__{variant}"
            prompts[part] = {"prompt": prompt, "positive": positive, "negative": negative, "file": file,
                             "variant": None if part == "head" else variant}
        breeds.append({"id": b["id"], "label": b.get("label", b["id"]), "hint": b.get("prompt_hint", ""),
                       "swatches": [c["hex"] for c in (colour.get("base"), colour.get("secondary")) if c and c.get("hex")],
                       "pattern": colour.get("pattern") or "", "markings": colour.get("markings") or [], "prompts": prompts})
    return {"species": db.get("species", "dog"), "parts": [{"id": p, "label": PARTS.get(p, p.replace("_", " ").capitalize()),
                                                             "short": SHORT.get(p, p[:2].capitalize())} for p in parts],
            "breeds": breeds}


def page(d: dict, part: str, db: str) -> str:
    blob = json.dumps({**d, "start": part, "db": db}).replace("</", "<\\/")
    title = f"{d['species'].capitalize()} part prompts"
    return TEMPLATE.replace("__TITLE__", html.escape(title)).replace("__DATA__", blob)


TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
:root { --bg: #fbf6f1; --panel: #ffffff; --ink: #2a2522; --muted: #7a6f66; --line: #e8ded4; --accent: #e8762b;
  --accent-ink: #ffffff; --done: #2f8a4c; --code: #f6efe8; --col: #fdf0e6; }
@media (prefers-color-scheme: dark) { :root { --bg: #1b1816; --panel: #262220; --ink: #f2ebe4; --muted: #a89c91;
  --line: #3a3430; --accent: #f08a3c; --done: #5cc47e; --code: #201c1a; --col: #33281f; } }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink); font: 16px/1.45 system-ui, -apple-system, sans-serif; }
.app { display: grid; grid-template-columns: 430px 1fr; height: 100vh; }
aside { border-right: 1px solid var(--line); background: var(--panel); display: flex; flex-direction: column; min-height: 0; }
.top { padding: 14px 14px 10px; border-bottom: 1px solid var(--line); }
.top h1 { font-size: 17px; margin: 0 0 4px; }
.progress { font-size: 13px; color: var(--muted); margin-bottom: 6px; }
.bar { height: 6px; border-radius: 3px; background: var(--line); overflow: hidden; margin-bottom: 10px; }
.bar > i { display: block; height: 100%; background: var(--done); width: 0; }
input[type=search], select { width: 100%; padding: 8px 10px; border-radius: 8px; border: 1px solid var(--line); background: var(--bg); color: inherit; font: inherit; }
.filters { display: flex; gap: 6px; margin-top: 8px; }
.filters button { flex: 1; }
.grid { display: grid; grid-template-columns: 1fr repeat(var(--n), 34px); align-items: center; }
.head { padding: 6px 10px 6px 14px; border-bottom: 1px solid var(--line); font-size: 12px; color: var(--muted); }
.head span { text-align: center; cursor: pointer; border-radius: 6px; padding: 2px 0; }
.head span.sel { background: var(--accent); color: var(--accent-ink); font-weight: 600; }
nav { overflow-y: auto; flex: 1; padding: 4px 0; }
nav .r { padding: 2px 10px 2px 14px; font-size: 14px; }
nav .r.cur { background: var(--col); }
nav .name { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; padding: 5px 6px 5px 0; cursor: pointer; }
nav .r.cur .name { font-weight: 600; }
nav .c { display: grid; place-items: center; height: 30px; cursor: pointer; border-radius: 6px; }
nav .c.sel { background: var(--col); }
nav .r.cur .c.here { outline: 2px solid var(--accent); outline-offset: -3px; }
.dot { width: 16px; height: 16px; border-radius: 50%; border: 2px solid var(--line); display: grid; place-items: center; font-size: 11px; }
.dot.on { background: var(--done); border-color: var(--done); color: #fff; }
.dot.none { border: 0; color: var(--muted); }
.tools { padding: 10px 14px; border-top: 1px solid var(--line); display: flex; gap: 6px; }
main { overflow-y: auto; padding: 24px 28px 40px; min-width: 0; }
.wrap { max-width: 860px; margin: 0 auto; }
.bar2 { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-bottom: 8px; }
.bar2 select { width: auto; font-weight: 600; }
.crumb { color: var(--muted); font-size: 14px; }
h2 { font-size: 28px; margin: 2px 0 6px; }
.hint { color: var(--muted); margin: 0 0 14px; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 18px; }
.chip { font-size: 13px; padding: 3px 10px; border-radius: 99px; background: var(--code); display: inline-flex; align-items: center; gap: 6px; }
.sw { width: 14px; height: 14px; border-radius: 50%; border: 1px solid var(--line); display: inline-block; }
.card { background: var(--panel); border: 1px solid var(--line); border-radius: 14px; padding: 16px; margin-bottom: 16px; }
.card h3 { margin: 0; font-size: 15px; }
.card p { margin: 0; }
.card p + p { margin-top: 8px; }
.row { display: flex; align-items: center; gap: 8px; justify-content: space-between; flex-wrap: wrap; margin-bottom: 10px; }
pre { margin: 0; white-space: pre-wrap; word-wrap: break-word; background: var(--code); border-radius: 10px; padding: 12px;
  font: 14px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; max-height: 340px; overflow-y: auto; }
.count, .muted { font-size: 13px; color: var(--muted); }
button { font: inherit; font-size: 14px; padding: 7px 12px; border-radius: 8px; border: 1px solid var(--line); background: var(--panel);
  color: inherit; cursor: pointer; }
button:hover { border-color: var(--accent); }
button:disabled { opacity: .45; cursor: default; }
button.primary { background: var(--accent); border-color: var(--accent); color: var(--accent-ink); font-weight: 600; }
button[aria-pressed=true] { background: var(--ink); color: var(--bg); border-color: var(--ink); }
details summary { cursor: pointer; color: var(--muted); font-size: 14px; margin-top: 10px; }
.happy { display: flex; align-items: center; gap: 12px; padding: 14px 16px; border-radius: 14px; border: 2px solid var(--line);
  background: var(--panel); cursor: pointer; font-size: 17px; font-weight: 600; width: 100%; text-align: left; }
.happy .box { width: 26px; height: 26px; border-radius: 7px; border: 2px solid var(--line); display: grid; place-items: center; font-size: 17px; flex: none; }
button.happy.on { border-color: var(--done); background: var(--panel); color: var(--ink); }
.happy.on .box { background: var(--done); border-color: var(--done); color: #fff; }
textarea { width: 100%; min-height: 70px; margin-top: 10px; padding: 10px; border-radius: 10px; border: 1px solid var(--line);
  background: var(--panel); color: inherit; font: inherit; resize: vertical; }
.nav { display: flex; gap: 8px; margin-top: 16px; flex-wrap: wrap; }
.nav .grow { flex: 1; }
code { font: 14px ui-monospace, Menlo, monospace; background: var(--code); padding: 2px 6px; border-radius: 6px; }
.link { color: var(--accent); cursor: pointer; text-decoration: underline; }
.toast { position: fixed; bottom: 18px; left: 50%; transform: translateX(-50%); background: var(--ink); color: var(--bg);
  padding: 8px 14px; border-radius: 99px; font-size: 14px; opacity: 0; transition: opacity .15s; pointer-events: none; }
.toast.show { opacity: 1; }
.keys { color: var(--muted); font-size: 12px; margin-top: 14px; }
.menu { display: none; }
@media (max-width: 860px) {
  .app { grid-template-columns: 1fr; height: auto; }
  aside { position: fixed; inset: 0 auto 0 0; width: min(430px, 92vw); z-index: 5; transform: translateX(-100%); transition: transform .2s; box-shadow: 0 0 30px #0004; }
  aside.open { transform: none; }
  main { padding: 14px 16px 40px; }
  .menu { display: inline-block; }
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
    <div class="grid head" id="cols"></div>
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
const KEY = `petpop-part-prompts:${D.species}:${D.db}`;
const PART_IDS = D.parts.map((p) => p.id);
document.documentElement.style.setProperty('--n', D.parts.length);
let S = { done: {}, notes: {}, breed: D.breeds[0] && D.breeds[0].id, part: D.start };
try { Object.assign(S, JSON.parse(localStorage.getItem(KEY) || '{}')); } catch (e) {}
try { // checks made on the pebble prompts, before the page kept them per database
  const old = D.db === 'dog_pebbles_simple' && JSON.parse(localStorage.getItem(`petpop-part-prompts:${D.species}`) || 'null');
  if (old) { Object.assign(S.done, old.done || {}); Object.assign(S.notes, old.notes || {}); localStorage.removeItem(`petpop-part-prompts:${D.species}`); }
} catch (e) {}
try { // checks from the heads-only page that came before this one (pebble prompts too)
  const old = D.db === 'dog_pebbles_simple' && JSON.parse(localStorage.getItem(`petpop-prompts:${D.species}:head`) || 'null');
  if (old) {
    for (const id of Object.keys(old.done || {})) S.done[`${id}|head`] = true;
    for (const [id, n] of Object.entries(old.notes || {})) if (n && !S.notes[`${id}|head`]) S.notes[`${id}|head`] = n;
    localStorage.removeItem(`petpop-prompts:${D.species}:head`);
  }
} catch (e) {}
if (!PART_IDS.includes(S.part)) S.part = PART_IDS[0];
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) {} };
let filter = 'all';
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const k = (breed, part) => `${breed}|${part}`;
const bi = () => Math.max(0, D.breeds.findIndex((b) => b.id === S.breed));
const has = (b, part) => !!b.prompts[part];
const partOf = (id) => D.parts.find((p) => p.id === id);

function toast(t) { const el = $('toast'); el.textContent = t; el.classList.add('show'); clearTimeout(toast.t); toast.t = setTimeout(() => el.classList.remove('show'), 1300); }
async function copy(text, what) {
  try { await navigator.clipboard.writeText(text); }
  catch (e) { const ta = document.createElement('textarea'); ta.value = text; document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove(); }
  toast(`${what} copied`);
}

function renderList() {
  const q = $('q').value.trim().toLowerCase();
  const withPart = D.breeds.filter((b) => has(b, S.part));
  const n = withPart.filter((b) => S.done[k(b.id, S.part)]).length;
  const all = D.breeds.reduce((t, b) => t + Object.keys(b.prompts).length, 0);
  const allDone = Object.keys(S.done).filter((x) => S.done[x]).length;
  $('progress').textContent = `${partOf(S.part).label}: ${n} of ${withPart.length} done · every part: ${allDone} of ${all}`;
  $('bar').style.width = `${(100 * n) / Math.max(1, withPart.length)}%`;
  $('cols').innerHTML = '<span style="text-align:left;cursor:default">Breed</span>' + D.parts.map((p) =>
    `<span data-part="${p.id}" class="${p.id === S.part ? 'sel' : ''}" title="${esc(p.label)}">${esc(p.short)}</span>`).join('');
  $('list').innerHTML = D.breeds.map((b, i) => {
    const done = S.done[k(b.id, S.part)];
    const hide = (q && !(b.label + ' ' + b.id).toLowerCase().includes(q)) || (filter === 'todo' && (done || !has(b, S.part))) || (filter === 'done' && !done);
    if (hide) return '';
    const cells = D.parts.map((p) => {
      const on = S.done[k(b.id, p.id)];
      const dot = !has(b, p.id) ? '<span class="dot none">–</span>' : `<span class="dot ${on ? 'on' : ''}">${on ? '&#10003;' : ''}</span>`;
      return `<span class="c ${p.id === S.part ? 'sel' : ''} ${p.id === S.part && b.id === S.breed ? 'here' : ''}" data-b="${b.id}" data-p="${p.id}" title="${esc(b.label)}: ${esc(p.label)}${on ? ' (done)' : ''}">${dot}</span>`;
    }).join('');
    return `<div class="grid r ${b.id === S.breed ? 'cur' : ''}" data-row="${b.id}"><span class="name" data-b="${b.id}">${i + 1}. ${esc(b.label)}</span>${cells}</div>`;
  }).join('');
  const cur = $('list').querySelector('.r.cur');
  if (cur) cur.scrollIntoView({ block: 'nearest' });
}

function renderMain() {
  const i = bi(), b = D.breeds[i], part = partOf(S.part), x = b && b.prompts[S.part];
  const picker = `<select id="part" aria-label="Part">${D.parts.map((p) => `<option value="${p.id}" ${p.id === S.part ? 'selected' : ''}>${esc(p.label)}</option>`).join('')}</select>`;
  const head = `<div class="bar2"><button class="menu" id="menu">&#9776; Breeds</button>${picker}
    <span class="crumb">${i + 1} of ${D.breeds.length} &middot; <code>${esc(b.id)}</code></span></div>
    <h2>${esc(b.label)} <span class="muted" style="font-size:.6em;font-weight:500">${esc(part.label.toLowerCase())}</span></h2>
    <p class="hint">${esc(b.hint)}</p>`;
  if (!x) {
    $('main').innerHTML = head + `<p>No ${esc(part.label.toLowerCase())} prompt for this breed in the database.</p>` + navHtml(i);
    wire(i, b, x); return;
  }
  const on = !!S.done[k(b.id, S.part)];
  const chips = [...b.swatches.map((h) => `<span class="chip"><span class="sw" style="background:${h}"></span>${h}</span>`),
    b.pattern && `<span class="chip">pattern: ${esc(b.pattern.replace(/_/g, ' '))}</span>`,
    ...b.markings.map((m) => `<span class="chip">${esc(m.replace(/_/g, ' '))}</span>`)].filter(Boolean).join('');
  let shared = '';
  if (x.variant) {
    const same = D.breeds.filter((o) => o.prompts[S.part] && o.prompts[S.part].variant === x.variant);
    const doneBy = same.filter((o) => S.done[k(o.id, S.part)]);
    shared = `<p class="muted">From the shared library (one ${esc(part.label.toLowerCase())} per variant, stretched to each breed):
      the <b>${esc(x.variant.replace(/_/g, ' '))}</b> variant, used by ${same.length} breed${same.length === 1 ? '' : 's'}${doneBy.length ? `, ticked on ${doneBy.length}` : ''}:
      ${same.map((o) => o.id === b.id ? `<b>${esc(o.label)}</b>` : `<span class="link" data-goto="${o.id}">${esc(o.label)}</span>${S.done[k(o.id, S.part)] ? ' &#10003;' : ''}`).join(', ')}</p>`;
  }
  $('main').innerHTML = head + `
    <div class="chips">${chips}</div>
    <div class="card">
      <div class="row"><h3>Prompt</h3><span class="count">${x.prompt.length} characters</span>
        <button class="primary" id="cp">Copy prompt</button></div>
      <pre>${esc(x.prompt)}</pre>
      <details><summary>Split: the prompt and its negative prompt, for separate boxes</summary>
        <div class="row" style="margin-top:10px"><h3>Prompt without the --no list</h3><span class="count">${x.positive.length} characters</span><button id="cpp">Copy</button></div>
        <pre>${esc(x.positive)}</pre>
        <div class="row" style="margin-top:10px"><h3>Negative prompt</h3><button id="cpn">Copy</button></div>
        <pre>${esc(x.negative)}</pre>
      </details>
    </div>
    <div class="card">
      <div class="row"><h3>Save the model as</h3><button id="cpf">Copy name</button></div>
      <p><code>${esc(x.file)}.glb</code> or <code>${esc(x.file)}.obj</code> (with its .mtl and textures), for Studio's Parts upload</p>
      ${shared}
    </div>
    <button class="happy ${on ? 'on' : ''}" id="happy" aria-pressed="${on}"><span class="box">${on ? '&#10003;' : ''}</span>
      ${on ? 'Happy with this one' : 'Mark as happy with it'}</button>
    <textarea id="notes" placeholder="Notes (seed, which image, what to redo)">${esc(S.notes[k(b.id, S.part)] || '')}</textarea>
    ${navHtml(i)}
    <div class="keys">Keys: &larr; &rarr; previous and next breed &middot; &uarr; &darr; previous and next part &middot; C copy the prompt &middot; H happy &middot; N next to do</div>`;
  wire(i, b, x);
}
function navHtml(i) {
  return `<div class="nav"><button id="prev" ${i === 0 ? 'disabled' : ''}>&larr; Previous</button><span class="grow"></span>
    <button id="todo">Next to do</button><button class="primary" id="next" ${i === D.breeds.length - 1 ? 'disabled' : ''}>Next &rarr;</button></div>`;
}
function wire(i, b, x) {
  $('part').onchange = (e) => go(i, e.target.value);
  $('menu').onclick = () => $('side').classList.toggle('open');
  $('prev').onclick = () => go(i - 1);
  $('next').onclick = () => go(i + 1);
  $('todo').onclick = nextTodo;
  document.querySelectorAll('[data-goto]').forEach((el) => (el.onclick = () => go(D.breeds.findIndex((o) => o.id === el.dataset.goto))));
  if (!x) return;
  $('cp').onclick = () => copy(x.prompt, 'Prompt');
  $('cpp').onclick = () => copy(x.positive, 'Prompt');
  $('cpn').onclick = () => copy(x.negative, 'Negative prompt');
  $('cpf').onclick = () => copy(x.file, 'File name');
  $('happy').onclick = toggle;
  $('notes').oninput = (e) => { const key = k(b.id, S.part); if (e.target.value) S.notes[key] = e.target.value; else delete S.notes[key]; save(); };
}

function go(i, part = S.part) {
  const b = D.breeds[Math.min(Math.max(i, 0), D.breeds.length - 1)];
  if (!b) return;
  S.breed = b.id; S.part = part; save();
  const hash = `#${b.id}/${part}`;
  if (location.hash !== hash) history.replaceState(null, '', hash);
  $('side').classList.remove('open');
  renderList(); renderMain(); document.querySelector('main').scrollTop = 0;
}
function toggle() {
  const b = D.breeds[bi()];
  if (!b.prompts[S.part]) return;
  const key = k(b.id, S.part);
  if (S.done[key]) delete S.done[key]; else S.done[key] = true;
  save(); renderList(); renderMain();
}
function nextTodo() {
  const i = bi(), n = D.breeds.length;
  for (let j = 1; j <= n; j++) { const b = D.breeds[(i + j) % n]; if (has(b, S.part) && !S.done[k(b.id, S.part)]) return go((i + j) % n); }
  toast(`Every ${partOf(S.part).label.toLowerCase()} is done`);
}

$('list').addEventListener('click', (e) => {
  const c = e.target.closest('[data-b]'); if (!c) return;
  go(D.breeds.findIndex((b) => b.id === c.dataset.b), c.dataset.p || S.part);
});
$('cols').addEventListener('click', (e) => { const c = e.target.closest('[data-part]'); if (c) go(bi(), c.dataset.part); });
$('q').addEventListener('input', renderList);
document.querySelectorAll('[data-f]').forEach((b) => b.addEventListener('click', () => {
  filter = b.dataset.f; document.querySelectorAll('[data-f]').forEach((x) => x.setAttribute('aria-pressed', String(x === b))); renderList();
}));
$('export').onclick = () => {
  const done = Object.keys(S.done).filter((x) => S.done[x]);
  const blob = new Blob([JSON.stringify({ species: D.species, db: D.db, done, notes: S.notes }, null, 1)], { type: 'application/json' });
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `${D.db}-checks.json`; a.click();
};
$('import').onclick = () => $('file').click();
$('file').onchange = async (e) => {
  try {
    const f = JSON.parse(await e.target.files[0].text());
    const part = f.part; // a file from the heads-only page: bare breed ids
    S.done = Object.fromEntries((f.done || []).map((id) => [part && !id.includes('|') ? k(id, part) : id, true]));
    S.notes = part ? Object.fromEntries(Object.entries(f.notes || {}).map(([id, n]) => [id.includes('|') ? id : k(id, part), n])) : (f.notes || {});
    save(); renderList(); renderMain(); toast('Checks imported');
  } catch (err) { toast('Not a checks file'); }
  e.target.value = '';
};
document.addEventListener('keydown', (e) => {
  if (e.target.matches('input, textarea, select') || e.metaKey || e.ctrlKey || e.altKey) return;
  const pi = PART_IDS.indexOf(S.part);
  if (e.key === 'ArrowRight') go(bi() + 1);
  else if (e.key === 'ArrowLeft') go(bi() - 1);
  else if (e.key === 'ArrowDown') { e.preventDefault(); go(bi(), PART_IDS[Math.min(pi + 1, PART_IDS.length - 1)]); }
  else if (e.key === 'ArrowUp') { e.preventDefault(); go(bi(), PART_IDS[Math.max(pi - 1, 0)]); }
  else if (e.key === 'c') { const x = D.breeds[bi()].prompts[S.part]; if (x) copy(x.prompt, 'Prompt'); }
  else if (e.key === 'h') toggle();
  else if (e.key === 'n') nextTodo();
});
const [hb, hp] = decodeURIComponent(location.hash.slice(1)).split('/');
const fromHash = D.breeds.findIndex((b) => b.id === hb);
go(fromHash >= 0 ? fromHash : bi(), PART_IDS.includes(hp) ? hp : S.part);
</script>
</body></html>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db", type=Path, default=ROOT / "data/breeds/dog_breeds_anatomical.json")
    ap.add_argument("--part", default="head", help="the part the page opens on (it remembers the last one picked)")
    ap.add_argument("--out", type=Path, default=ROOT / "var" / "part-prompts.html")
    a = ap.parse_args()
    d = data(json.loads(a.db.read_text()))
    if a.part not in [p["id"] for p in d["parts"]]:
        raise SystemExit(f"no {a.part} prompts in {a.db} (parts: {', '.join(p['id'] for p in d['parts'])})")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(page(d, a.part, a.db.stem))
    counts = ", ".join(f"{p['id']} {sum(p['id'] in b['prompts'] for b in d['breeds'])}" for p in d["parts"])
    print(f"{a.out}: {len(d['breeds'])} breeds; prompts per part: {counts}")


if __name__ == "__main__":
    main()
