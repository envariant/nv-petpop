#!/usr/bin/env python3
"""A page for reviewing and reshaping every breed's body, one breed at a time, served from a small local server.

    .venv/bin/python scripts/breeds/body_editor.py            # http://127.0.0.1:8766 (make body-editor)
    .venv/bin/python scripts/breeds/body_editor.py --port 8800 --reviews other.json

Each breed is drawn in primitives from a few parameters (schema body-shape-1, scripts/breeds/body_shape.js, the one
geometry the page and the scripts share): the trunk and neck as one shape, from a wedge to an oblong, leaning about the
withers; a pivot for each leg fixed in the trunk, so it moves as the trunk is reshaped; each leg's sections and foot,
each with a length and a width; the breed's own head; its tail. A breed starts from its fitted proportions
(data/breeds/dog_body_proportions.json) and head (dog_head_profiles.json, dog_head_scale.json).

The reviewer changes the parameters with sliders or by dragging the joints, marks the breed "looks right" or "needs
work", and adds notes. Every change is saved as it is made by the server, into one JSON file,
data/breeds/dog_body_reviews.json (--reviews to put it elsewhere): each breed's shape, verdict, notes, reviewer and
time, there after a refresh and in any browser on this computer, and committable. The server listens on this
computer only (127.0.0.1).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import tempfile
import threading
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BREEDS = REPO / "data/breeds"
SHAPE_JS = Path(__file__).with_name("body_shape.js")
REVIEWS = BREEDS / "dog_body_reviews.json"
SHAPE_SCHEMA = "body-shape-1"
TAILS = {"bob", "curled", "sickle", "plume", "sabre", "whip", "otter"}
GROUP_KEYS = {"trunk", "neck", "head", "fore", "hind", "tail"}
VERDICTS = {"", "right", "fix"}


def read(name: str) -> dict:
    return json.loads((BREEDS / name).read_text())


def data() -> dict:
    """Every breed the page shows: its facts, its fitted proportions and what its head is drawn from."""
    fit = read("dog_body_proportions.json")["breeds"]
    heads = read("dog_head_profiles.json")["breeds"]
    scale = read("dog_head_scale.json")["breeds"]
    names = {b["id"]: b.get("short_label") or b["label"] for b in read("dog.json")["breeds"]}
    ids = sorted(fit)
    breeds = []
    for n, bid in enumerate(ids, 1):
        f, sc = fit[bid], scale[bid]
        breeds.append({
            "id": bid, "n": n, "label": names.get(bid, bid.replace("_", " ").title()),
            "height_cm": f["height_cm"], "weight_kg": sc["inputs"]["weight_kg"], "head_scale": sc["scale"],
            "measured": bool(f.get("measured")), "fit": f,
            "ctx": {"head": heads[bid], "headLengthCm": sc["head_cm"]["length"], "headSeen": f.get("head_seen", 1.0),
                    "heightCm": f["height_cm"]},
        })
    height = {b: fit[b]["height_cm"] for b in ids}
    return {"species": "dog", "breeds": breeds, "smallest": min(height, key=height.get),
            "largest": max(height, key=height.get)}


def read_reviews(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text())
    return {"schema": "body-reviews-1", "shape_schema": SHAPE_SCHEMA, "breeds": {}}


def check_review(body: dict) -> dict:
    """The review as it is kept, or ValueError: a shape of the right structure (the page holds the ranges), a known
    verdict, short notes and name."""
    shape = body.get("shape")
    if shape is not None:
        if not isinstance(shape, dict) or shape.get("schema") != SHAPE_SCHEMA:
            raise ValueError(f"shape: not a {SHAPE_SCHEMA} shape")
        if set(shape) - {"schema"} != GROUP_KEYS:
            raise ValueError(f"shape: groups must be {sorted(GROUP_KEYS)}")
        for g in GROUP_KEYS:
            if not isinstance(shape[g], dict):
                raise ValueError(f"shape.{g}: not an object")
            for k, v in shape[g].items():
                if g == "tail" and k == "kind":
                    if v not in TAILS:
                        raise ValueError(f"shape.tail.kind: {v!r} is not one of {sorted(TAILS)}")
                elif not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
                    raise ValueError(f"shape.{g}.{k}: not a number")
    verdict = body.get("verdict") or ""
    if verdict not in VERDICTS:
        raise ValueError(f"verdict: {verdict!r} is not one of right, fix")
    notes, reviewer = str(body.get("notes") or ""), str(body.get("reviewer") or "")
    if len(notes) > 4000 or len(reviewer) > 80:
        raise ValueError("notes or reviewer too long")
    return {"shape": shape, "verdict": verdict, "notes": notes, "reviewer": reviewer}


def write_reviews(path: Path, doc: dict) -> None:
    """All of it to a temporary file beside the target, then moved over it: a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".reviews-", suffix=".json")
    with os.fdopen(fd, "w") as fh:
        fh.write(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def page(d: dict) -> str:
    blob = json.dumps(d, separators=(",", ":")).replace("</", "<\\/")
    return TEMPLATE.replace("__SHAPE_JS__", SHAPE_JS.read_text().replace("</", "<\\/")).replace("__DATA__", blob)


TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Breed bodies</title>
<style>
:root { --ink: #1d1f23; --muted: #6b717b; --faint: #9aa0a8; --line: #d9dce1; --grid: #eef0f3; --body: #3b4049;
  --far: #7a808a; --head: #ff8a3d; --ear: #c4621f; --ghost: #e4e6ea; --paper: #ffffff; --wash: #f6f7f9; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--paper); color: var(--ink); font: 14px/1.4 "Helvetica Neue", Helvetica, Arial, sans-serif; }
.app { display: grid; grid-template-columns: 270px minmax(0, 1fr) 360px; height: 100vh; }
aside, .panel { display: flex; flex-direction: column; min-height: 0; }
aside { border-right: 1px solid var(--line); }
.panel { border-left: 1px solid var(--line); }
h1 { font-size: 18px; margin: 0 0 2px; font-weight: 700; }
.pad { padding: 14px 16px; }
.muted { color: var(--muted); }
.small { font-size: 12px; }
.bar { height: 3px; background: var(--grid); margin: 8px 0 10px; }
.bar > i { display: block; height: 100%; background: var(--body); width: 0; }
input[type=search], input[type=text], select, textarea { font: inherit; color: inherit; border: 1px solid var(--line);
  border-radius: 2px; background: var(--paper); padding: 6px 8px; width: 100%; }
textarea { min-height: 90px; resize: vertical; }
.seg { display: flex; margin-top: 8px; border: 1px solid var(--line); }
.seg button { flex: 1 1 auto; border: 0; border-radius: 0; padding: 5px 6px; font-size: 12px; white-space: nowrap; }
.seg button + button { border-left: 1px solid var(--line); }
button { font: inherit; color: inherit; background: var(--paper); border: 1px solid var(--line); border-radius: 2px;
  padding: 6px 10px; cursor: pointer; }
button:hover { border-color: var(--faint); }
button[aria-pressed=true] { background: var(--ink); color: var(--paper); border-color: var(--ink); }
nav { overflow-y: auto; flex: 1; border-top: 1px solid var(--line); }
nav .r { display: flex; align-items: center; gap: 8px; padding: 5px 16px; cursor: pointer; white-space: nowrap; }
nav .r:hover { background: var(--wash); }
nav .r.cur { background: var(--wash); font-weight: 700; }
nav .n { width: 26px; color: var(--faint); font-size: 12px; text-align: right; flex: none; }
nav .name { flex: 1; overflow: hidden; text-overflow: ellipsis; }
.mark { width: 10px; height: 10px; border: 1.5px solid var(--faint); flex: none; }
.mark.right { background: var(--body); border-color: var(--body); }
.mark.fix { background: var(--head); border-color: var(--head); }
.mark.edited { border-color: var(--body); }
.who { border-top: 1px solid var(--line); }
main { display: flex; flex-direction: column; min-width: 0; min-height: 0; }
.head { display: flex; align-items: baseline; gap: 14px; padding: 14px 20px 8px; flex-wrap: wrap; }
.head h2 { font-size: 26px; margin: 0; font-weight: 700; }
.head .grow { flex: 1; }
.tools { display: flex; gap: 6px; padding: 0 20px 8px; flex-wrap: wrap; align-items: center; }
.tools label { display: inline-flex; gap: 5px; align-items: center; margin-right: 10px; cursor: pointer; }
.stage { flex: 1; min-height: 0; position: relative; border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); }
svg { width: 100%; height: 100%; display: block; touch-action: none; user-select: none; }
.handle { fill: var(--paper); stroke: #2a7de1; cursor: grab; }
.handle:hover, .handle.on { fill: #2a7de1; }
.problems { padding: 8px 20px; color: var(--ear); min-height: 34px; }
.panel .scroll { overflow-y: auto; flex: 1; }
.group { border-bottom: 1px solid var(--line); }
.group > summary { list-style: none; cursor: pointer; padding: 10px 16px; font-weight: 700; display: flex; align-items: center; gap: 8px; }
.group > summary::-webkit-details-marker { display: none; }
.group > summary::before { content: '+'; color: var(--faint); width: 10px; }
.group[open] > summary::before { content: '\2212'; }
.group > summary .act { margin-left: auto; font-weight: 400; font-size: 12px; padding: 2px 8px; }
.p { display: grid; grid-template-columns: 1fr 64px; gap: 2px 8px; padding: 4px 16px 6px 34px; align-items: center; }
.p label { font-size: 13px; display: flex; gap: 6px; align-items: baseline; }
.p label .cm { color: var(--faint); font-size: 12px; margin-left: auto; }
.p input[type=number] { font: inherit; font-size: 12px; width: 64px; border: 1px solid var(--line); border-radius: 2px; padding: 2px 4px; text-align: right; }
.p input[type=range] { grid-column: 1 / -1; width: 100%; accent-color: var(--body); margin: 0; }
.p .chg { width: 7px; height: 7px; border-radius: 50%; background: var(--head); display: none; cursor: pointer; flex: none; align-self: center; }
.p.changed .chg { display: inline-block; }
.review { border-top: 1px solid var(--line); padding: 12px 16px 14px; }
.verdict { display: flex; gap: 6px; margin-bottom: 8px; }
.verdict button { flex: 1; font-weight: 700; }
.verdict button.right[aria-pressed=true] { background: var(--body); border-color: var(--body); }
.verdict button.fix[aria-pressed=true] { background: var(--head); border-color: var(--head); color: var(--ink); }
.saved { margin-top: 6px; font-size: 12px; color: var(--muted); }
.keys { font-size: 12px; color: var(--faint); padding: 0 20px 10px; }
</style></head>
<body>
<div class="app">
  <aside>
    <div class="pad">
      <h1>Breed bodies</h1>
      <div class="muted small" id="progress"></div>
      <div class="bar"><i id="bar"></i></div>
      <input type="search" id="q" placeholder="Find a breed" aria-label="Find a breed">
      <div class="seg" id="filters">
        <button data-f="all" aria-pressed="true">All</button><button data-f="todo">To do</button><button data-f="right">Right</button><button data-f="fix">Needs work</button>
      </div>
    </div>
    <nav id="list"></nav>
    <div class="pad who"><label class="small muted" for="reviewer">Reviewer</label><input type="text" id="reviewer" placeholder="Your name"></div>
  </aside>
  <main>
    <div class="head"><h2 id="name"></h2><span class="muted" id="facts"></span><span class="grow"></span>
      <button id="prev">&lsaquo; Previous</button><button id="next">Next &rsaquo;</button></div>
    <div class="tools">
      <label><input type="checkbox" id="joints" checked> Joints</label>
      <label><input type="checkbox" id="start"> Starting shape</label>
      <label><input type="checkbox" id="ghosts"> Smallest and largest breeds</label>
      <span class="muted small">Grid lines every 10 cm. Drag a leg pivot, the nape or a foot. The starting shape shows behind in pale orange.</span>
    </div>
    <div class="stage"><svg id="view"></svg></div>
    <div class="problems" id="problems"></div>
    <div class="keys">J / K or the arrow keys: next and previous breed.</div>
  </main>
  <section class="panel">
    <div class="scroll" id="params"></div>
    <div class="review">
      <div class="verdict"><button class="right" id="v-right">Looks right</button><button class="fix" id="v-fix">Needs work</button></div>
      <textarea id="notes" placeholder="Notes: what looks wrong, and what it should be"></textarea>
      <div style="display:flex;gap:6px;margin-top:8px"><button id="reset">Back to the starting shape</button></div>
      <div class="saved" id="saved"></div>
    </div>
  </section>
</div>
<script>__SHAPE_JS__</script>
<script>
'use strict';
const D = __DATA__;
const BS = window.BodyShape;
const $ = (id) => document.getElementById(id);
const byId = Object.fromEntries(D.breeds.map((b) => [b.id, b]));
const order = D.breeds.map((b) => b.id);
const NS = 'http://www.w3.org/2000/svg';
const COLOUR = { far: '#7a808a', body: '#3b4049', head: '#ff8a3d', ear: '#c4621f', dark: '#1d1f23' };
const clone = (o) => JSON.parse(JSON.stringify(o));
const starts = {};
const start = (id) => (starts[id] ||= BS.defaults(byId[id].fit, byId[id].ctx));
let reviews = {};
let cur = null, S = null, box = null, filter = 'all', dragging = null, saveTimer = null, lastBuild = null;

// ------------------------------------------------------------------ the list
function status(id) {
  const r = reviews[id];
  if (!r) return '';
  return r.verdict || (r.shape ? 'edited' : '');
}
function renderList() {
  const q = $('q').value.trim().toLowerCase();
  const done = order.filter((id) => reviews[id] && reviews[id].verdict).length;
  $('progress').textContent = `${done} of ${order.length} reviewed · ${order.filter((id) => status(id) === 'fix').length} need work`;
  $('bar').style.width = `${(100 * done) / order.length}%`;
  $('list').innerHTML = '';
  for (const id of order) {
    const b = byId[id], st = status(id);
    if (q && !b.label.toLowerCase().includes(q) && !id.includes(q)) continue;
    if (filter === 'todo' && reviews[id] && reviews[id].verdict) continue;
    if ((filter === 'right' || filter === 'fix') && st !== filter) continue;
    const r = document.createElement('div');
    r.className = 'r' + (id === cur ? ' cur' : '');
    r.innerHTML = `<span class="n">${b.n}</span><span class="name"></span><span class="mark ${st}"></span>`;
    r.querySelector('.name').textContent = b.label;
    r.onclick = () => open(id);
    $('list').appendChild(r);
  }
  const c = $('list').querySelector('.cur');
  if (c) c.scrollIntoView({ block: 'nearest' });
}

// ------------------------------------------------------------------ the parameters
const H = () => byId[cur].height_cm;
const fmt = (v, step) => { const d = Math.max(0, -Math.floor(Math.log10(step))); return (+v).toFixed(d); };
function renderParams() {
  const holder = $('params');
  holder.innerHTML = '';
  const shown = JSON.parse(localStorage.getItem('body-editor-open') || '["trunk","neck","head"]');
  for (const [g, title] of Object.entries(BS.GROUPS)) {
    const det = document.createElement('details');
    det.className = 'group';
    det.open = shown.includes(g);
    det.ontoggle = () => {
      const now = [...document.querySelectorAll('.group')].filter((x) => x.open).map((x) => x.dataset.g);
      localStorage.setItem('body-editor-open', JSON.stringify(now));
    };
    det.dataset.g = g;
    const sum = document.createElement('summary');
    sum.textContent = title;
    if (g === 'fore' || g === 'hind') {
      const fit = document.createElement('button');
      fit.className = 'act';
      fit.textContent = 'Fit to the ground';
      fit.title = 'Stretch or shrink the two upper sections together so the foot just reaches the ground';
      fit.onclick = (e) => { e.preventDefault(); BS.fitLeg(S, g, g === 'fore' ? 0.97 : 0.88); changed(); syncParams(); };
      sum.appendChild(fit);
    }
    det.appendChild(sum);
    if (g === 'tail') {
      const p = document.createElement('div');
      p.className = 'p';
      p.dataset.key = 'tail.kind';
      p.innerHTML = '<label>Tail kind<span class="chg" title="Back to the starting value"></span></label><select></select>';
      const sel = p.querySelector('select');
      sel.style.gridColumn = '1 / -1';
      for (const k of BS.TAILS) sel.add(new Option(k, k));
      sel.onchange = () => { S.tail.kind = sel.value; changed(); syncParams(); };
      p.querySelector('.chg').onclick = () => { S.tail.kind = start(cur).tail.kind; changed(); syncParams(); };
      det.appendChild(p);
    }
    for (const [gg, k, label, lo, hi, step, unit] of BS.PARAMS) {
      if (gg !== g) continue;
      const p = document.createElement('div');
      p.className = 'p';
      p.dataset.key = `${g}.${k}`;
      p.innerHTML = `<label><span></span><span class="chg" title="Back to the starting value"></span><span class="cm"></span></label>
        <input type="number" min="${lo}" max="${hi}" step="${step}"><input type="range" min="${lo}" max="${hi}" step="${step}">`;
      p.querySelector('label span').textContent = label + (unit === 'deg' ? ', °' : unit === 'x' ? ', ×' : unit === 'H' ? ', H' : '');
      const [num, range] = p.querySelectorAll('input');
      const set = (v) => { v = Math.min(hi, Math.max(lo, +v)); if (!Number.isFinite(v)) return; S[g][k] = v; changed(); syncParams(p.dataset.key); };
      range.oninput = () => set(range.value);
      num.onchange = () => set(num.value);
      p.querySelector('.chg').onclick = () => { S[g][k] = start(cur)[g][k]; changed(); syncParams(); };
      det.appendChild(p);
    }
    holder.appendChild(det);
  }
  syncParams();
}
function syncParams(skip) {
  const st = start(cur);
  for (const p of document.querySelectorAll('.p')) {
    const [g, k] = p.dataset.key.split('.');
    const v = S[g][k];
    p.classList.toggle('changed', k === 'kind' ? v !== st[g][k] : Math.abs(v - st[g][k]) > 1e-6);
    if (k === 'kind') { p.querySelector('select').value = v; continue; }
    const spec = BS.PARAMS.find((x) => x[0] === g && x[1] === k);
    const [num, range] = p.querySelectorAll('input');
    if (p.dataset.key !== skip || document.activeElement !== num) num.value = fmt(v, spec[5]);
    range.value = v;
    p.querySelector('.cm').textContent = spec[6] === 'H' ? `${(v * H()).toFixed(1)} cm` : '';
  }
}

// ------------------------------------------------------------------ the drawing
const el = (name, attrs, parent) => {
  const e = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (parent) parent.appendChild(e);
  return e;
};
const path = (pts, k) => 'M' + pts.map(([x, y]) => `${(x * k).toFixed(2)},${(y * k).toFixed(2)}`).join('L') + 'Z';
function bboxOf(parts, k) {
  let x0 = Infinity, x1 = -Infinity, y1 = 0;
  for (const [, p] of parts) for (const [x, y] of p) { x0 = Math.min(x0, x * k); x1 = Math.max(x1, x * k); y1 = Math.max(y1, y * k); }
  return [x0, x1, y1];
}
function frameBox() {
  // the view fits the dog as it starts and as it is, with room around; ghosts widen it
  const k = H();
  const parts = [...BS.build(S, byId[cur].ctx).parts, ...BS.build(start(cur), byId[cur].ctx).parts];
  let [x0, x1, y1] = bboxOf(parts, k);
  if ($('ghosts').checked) for (const g of [D.smallest, D.largest]) {
    const b = byId[g], gb = bboxOf(BS.build(reviews[g]?.shape || start(g), b.ctx).parts, b.height_cm);
    x0 = Math.min(x0, gb[0]); x1 = Math.max(x1, gb[1]); y1 = Math.max(y1, gb[2]);
  }
  const m = Math.max(x1 - x0, y1) * 0.12;
  return { x: x0 - m, w: x1 - x0 + 2 * m, top: y1 + m, bottom: -m * 0.6 };
}
function draw() {
  const svg = $('view'), k = H();
  const built = BS.build(S, byId[cur].ctx);
  lastBuild = built;
  const [x0, x1, y1] = bboxOf(built.parts, k);
  if (!box || x0 < box.x || x1 > box.x + box.w || y1 > box.top) box = frameBox();
  svg.setAttribute('viewBox', `${box.x} ${-box.top} ${box.w} ${box.top - box.bottom}`);
  svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');
  svg.innerHTML = '';
  const g = el('g', { transform: 'scale(1,-1)' }, svg);
  const px = box.w / Math.max(svg.clientWidth, 1);           // cm per screen pixel
  for (let y = 10; y < box.top; y += 10) {
    el('line', { x1: box.x, x2: box.x + box.w, y1: y, y2: y, stroke: y % 50 ? '#eef0f3' : '#d9dce1', 'stroke-width': px }, g);
    if (y % 50 === 0) { const t = el('text', { x: box.x + 6 * px, y: -y - 4 * px, 'font-size': 11 * px, fill: '#9aa0a8', transform: 'scale(1,-1)' }, g); t.textContent = `${y} cm`; }
  }
  for (let x = Math.ceil(box.x / 10) * 10; x < box.x + box.w; x += 10)
    el('line', { x1: x, x2: x, y1: 0, y2: box.top, stroke: '#f3f4f6', 'stroke-width': px }, g);
  if ($('ghosts').checked) for (const gid of [D.largest, D.smallest]) {
    const b = byId[gid];
    for (const [part, p] of BS.build(reviews[gid]?.shape || start(gid), b.ctx).parts)
      if (part !== 'far' && part !== 'ear' && part !== 'dark') el('path', { d: path(p, b.height_cm), fill: '#e4e6ea' }, g);
  }
  if ($('start').checked)                                    // the starting shape behind, pale: it shows where the dog moved
    for (const [part, p] of BS.build(start(cur), byId[cur].ctx).parts)
      if (part !== 'far') el('path', { d: path(p, k), fill: '#ffd3b0' }, g);
  for (const [part, p] of built.parts) el('path', { d: path(p, k), fill: COLOUR[part] }, g);
  el('line', { x1: box.x, x2: box.x + box.w, y1: 0, y2: 0, stroke: '#9aa0a8', 'stroke-width': 1.5 * px }, g);
  if ($('joints').checked) {
    for (const leg of ['fore', 'hind']) {
      const j = built.joints[leg];
      el('path', { d: 'M' + j.map(([x, y]) => `${x * k},${y * k}`).join('L'), fill: 'none', stroke: '#2a7de1', 'stroke-width': px, opacity: 0.6 }, g);
      handle(g, j[0], `${leg}-pivot`, px * 6, k);
      j.slice(1, 3).forEach((p) => el('circle', { cx: p[0] * k, cy: p[1] * k, r: px * 3, fill: '#2a7de1' }, g));
      handle(g, j[3], `${leg}-foot`, px * 6, k);
    }
    handle(g, built.nape, 'nape', px * 6, k);
  }
  $('problems').textContent = built.problems.map((p) => p.text.replace(/([0-9.]+) H/, (_, v) => `${(v * k).toFixed(1)} cm`)).join(' · ');
}
function handle(g, p, name, r, k) {
  const c = el('circle', { cx: p[0] * k, cy: p[1] * k, r, class: 'handle' + (dragging === name ? ' on' : ''), 'stroke-width': r / 3 }, g);
  c.dataset.h = name;
  c.addEventListener('pointerdown', (e) => { dragging = name; $('view').setPointerCapture(e.pointerId); e.preventDefault(); });
}
function pointer(e) {
  const svg = $('view'), pt = svg.createSVGPoint();
  pt.x = e.clientX; pt.y = e.clientY;
  const q = pt.matrixTransform(svg.getScreenCTM().inverse());
  return [q.x / H(), -q.y / H()];
}
const lim = (g, k, v) => { const s = BS.PARAMS.find((x) => x[0] === g && x[1] === k); return Math.min(s[4], Math.max(s[3], v)); };
$('view').addEventListener('pointermove', (e) => {
  if (!dragging) return;
  const p = pointer(e), f = BS.frame(S.trunk), W = f.W;
  if (dragging === 'nape') {
    const d = [p[0] - W[0], p[1] - W[1]];
    S.neck.angle = +lim('neck', 'angle', (Math.atan2(d[1], d[0]) * 180) / Math.PI).toFixed(1);
    S.neck.length = +lim('neck', 'length', Math.hypot(d[0], d[1])).toFixed(3);
  } else {
    const [leg, what] = dragging.split('-');
    if (what === 'foot') S[leg].stance = +lim(leg, 'stance', p[0] - lastBuild.joints[leg][0][0]).toFixed(3);
    else {
      const q = BS.rot(p, W, -(S.trunk.lean * Math.PI) / 180), x = q[0];
      const top = f.top(x), bot = f.bottom(x);
      S[leg].u = +lim(leg, 'u', x / f.L).toFixed(3);
      S[leg].v = +lim(leg, 'v', (q[1] - bot) / Math.max(top - bot, 1e-6)).toFixed(3);
    }
  }
  changed();
  syncParams();
});
const endDrag = () => { if (dragging) { dragging = null; draw(); } };
$('view').addEventListener('pointerup', endDrag);
$('view').addEventListener('pointercancel', endDrag);
window.addEventListener('resize', () => cur && draw());

// ------------------------------------------------------------------ the review, saved as it changes
function renderReview() {
  const r = reviews[cur] || {};
  $('v-right').setAttribute('aria-pressed', r.verdict === 'right');
  $('v-fix').setAttribute('aria-pressed', r.verdict === 'fix');
  $('notes').value = r.notes || '';
  $('saved').textContent = r.saved_at ? `Saved ${new Date(r.saved_at).toLocaleString()}${r.reviewer ? ` by ${r.reviewer}` : ''}` : 'Not reviewed yet';
}
function edited() {
  const st = start(cur);
  return JSON.stringify(S) !== JSON.stringify(st);
}
function changed() {
  draw();
  queueSave();
}
function queueSave() {
  clearTimeout(saveTimer);
  $('saved').textContent = 'Saving…';
  const id = cur;
  saveTimer = setTimeout(() => save(id), 500);
}
async function save(id) {
  const r = reviews[id] || {};
  const body = { shape: id === cur && edited() ? S : (id === cur ? null : r.shape), verdict: r.verdict || '', notes: r.notes || '',
    reviewer: $('reviewer').value.trim() };
  try {
    const res = await fetch(`/reviews/${id}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    if (!res.ok) throw new Error(await res.text());
    reviews[id] = await res.json();
    if (id === cur) renderReview();
    renderList();
  } catch (err) {
    $('saved').textContent = `Not saved: ${err.message}`;
  }
}
function setVerdict(v) {
  reviews[cur] = { ...(reviews[cur] || {}), verdict: (reviews[cur] || {}).verdict === v ? '' : v };
  renderReview();
  queueSave();
}
$('v-right').onclick = () => setVerdict('right');
$('v-fix').onclick = () => setVerdict('fix');
$('notes').oninput = () => { reviews[cur] = { ...(reviews[cur] || {}), notes: $('notes').value }; queueSave(); };
$('reset').onclick = () => { S = clone(start(cur)); box = null; changed(); syncParams(); };
$('reviewer').value = localStorage.getItem('body-editor-reviewer') || '';
$('reviewer').onchange = () => localStorage.setItem('body-editor-reviewer', $('reviewer').value.trim());

// ------------------------------------------------------------------ moving between breeds
function open(id) {
  if (saveTimer && cur) { clearTimeout(saveTimer); save(cur); }
  cur = id;
  S = clone(reviews[id]?.shape || start(id));
  box = null;
  const b = byId[id];
  $('name').textContent = `${b.n}. ${b.label}`;
  $('facts').textContent = `${b.height_cm.toFixed(0)} cm at the withers, ${b.weight_kg.toFixed(0)} kg · head ${b.head_scale.toFixed(2)} × a Labrador's` +
    (b.measured ? '' : ' · no side-view photo: started from similar breeds');
  history.replaceState(null, '', `#${id}`);
  renderParams();
  renderReview();
  renderList();
  draw();
}
function step(d) { const i = order.indexOf(cur); open(order[(i + d + order.length) % order.length]); }
$('prev').onclick = () => step(-1);
$('next').onclick = () => step(1);
document.addEventListener('keydown', (e) => {
  if (/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) return;
  if (e.key === 'j' || e.key === 'ArrowDown' || e.key === 'ArrowRight') { step(1); e.preventDefault(); }
  if (e.key === 'k' || e.key === 'ArrowUp' || e.key === 'ArrowLeft') { step(-1); e.preventDefault(); }
});
$('q').oninput = renderList;
for (const b of $('filters').querySelectorAll('button')) b.onclick = () => {
  filter = b.dataset.f;
  for (const x of $('filters').querySelectorAll('button')) x.setAttribute('aria-pressed', x === b);
  renderList();
};
for (const id of ['joints', 'start', 'ghosts']) $(id).onchange = () => { box = null; draw(); };

window.addEventListener('hashchange', () => { const id = decodeURIComponent(location.hash.slice(1)); if (byId[id] && id !== cur) open(id); });
fetch('/reviews').then((r) => r.json()).then((doc) => {
  reviews = doc.breeds || {};
  const want = decodeURIComponent(location.hash.slice(1));
  open(byId[want] ? want : order[0]);
});
</script>
</body></html>
"""


def make_server(reviews: Path, port: int) -> ThreadingHTTPServer:
    """The page at /, read afresh from the data on each load; the reviews at /reviews (GET) and /reviews/<breed>
    (POST: one breed's shape, verdict, notes and reviewer)."""
    lock = threading.Lock()
    known = {b["id"] for b in data()["breeds"]}

    class Handler(BaseHTTPRequestHandler):
        def send(self, code: int, body: bytes, kind: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            p = self.path.split("?")[0]
            if p in ("/", "/index.html"):
                self.send(200, page(data()).encode(), "text/html; charset=utf-8")
            elif p == "/reviews":
                with lock:
                    self.send(200, json.dumps(read_reviews(reviews)).encode(), "application/json")
            else:
                self.send(404, b"not found", "text/plain")

        def do_POST(self) -> None:  # noqa: N802
            m = re.fullmatch(r"/reviews/([a-z0-9_]{1,48})", self.path.split("?")[0])
            if not m:
                return self.send(404, b"not found", "text/plain")
            bid = m.group(1)
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1 << 20)) or b"{}")
                review = check_review(body)
            except (ValueError, json.JSONDecodeError) as exc:
                return self.send(400, str(exc).encode(), "text/plain")
            with lock:
                if bid not in known:
                    return self.send(404, f"no breed {bid}".encode(), "text/plain")
                doc = read_reviews(reviews)
                if review["shape"] is None and not review["verdict"] and not review["notes"]:
                    doc["breeds"].pop(bid, None)          # nothing left to keep
                    saved = {}
                else:
                    saved = {**review, "saved_at": datetime.now(UTC).isoformat(timespec="seconds")}
                    doc["breeds"][bid] = saved
                doc["breeds"] = dict(sorted(doc["breeds"].items()))
                write_reviews(reviews, doc)
            self.send(200, json.dumps(saved).encode(), "application/json")

        def log_message(self, fmt: str, *args) -> None:  # quiet: one line per save is noise
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(reviews: Path, port: int) -> None:
    httpd = make_server(reviews, port)
    shown = reviews.relative_to(REPO) if reviews.is_relative_to(REPO) else reviews
    print(f"breed bodies: http://127.0.0.1:{httpd.server_port}/  (reviews in {shown}; Ctrl-C to stop)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--reviews", type=Path, default=REVIEWS, help="the reviews file (default: data/breeds/dog_body_reviews.json)")
    a = ap.parse_args()
    serve(a.reviews.resolve(), a.port)


if __name__ == "__main__":
    main()
