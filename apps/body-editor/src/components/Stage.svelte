<script lang="ts">
  /** The dog to scale in cm on a 10 cm grid, as the contact sheets draw it, with handles to drag. */
  import * as BS from '@petpop/body-shape';
  import type { Param, Part, Point, Shape } from '@petpop/body-shape';
  import { editor, type ScaleHandle } from '../lib/editor.svelte';
  import PressMenu from './PressMenu.svelte';
  import KindStrip from './KindStrip.svelte';
  import ShapeSlider from './ShapeSlider.svelte';
  import { smoothPath } from '../lib/smooth';
  import type { Snippet } from 'svelte';

  /** what floats on the drawing: the card */
  let { children }: { children?: Snippet } = $props();
  // The card floats at the bottom right (or left). Closed, the dog is drawn from the far side with a little room on the
  // card's: on the right, the head, which reaches past the fore paws, sits above it and the paws stay clear; on the
  // left, the rump and tail above it and the hind paws clear. Open, the dog moves out of its way.
  const PAD = 40;
  const open = $derived(editor.showParams || editor.showVersions);
  const onRight = $derived(editor.cardSide === 'right');
  // Closed, where the room is short (a tablet), the dog either shrinks until its paws end clear of the card or rises
  // above it, whichever leaves it bigger. near: the inset on the card's side.
  const fitted = $derived.by(() => {
    if (open) return { near: editor.cardW + 16, bottom: 0 };
    if (!view) return { near: PAD, bottom: 0 };
    const vh = view.top - view.bottom, scale = (w: number, h: number) => Math.min(w / view.w, h / vh);
    const s0 = scale(width - PAD, height);
    const room = width - 8 - editor.cardW - 12;
    const reach = onRight ? view.paw - view.x : view.x + view.w - view.rear;   // from the far edge to the nearest paw
    const sClear = Math.min(s0, room / Math.max(reach, 1e-6));
    if (sClear >= s0) return { near: PAD, bottom: 0 };
    const above = editor.cardH + 16, sUp = scale(width - PAD, height - above);
    return sClear >= sUp ? { near: width - sClear * view.w, bottom: 0 } : { near: PAD, bottom: above };
  });
  let svgW = $state(800);
  let svgH = $state(600);

  const FILL: Record<Part, string> = {
    far: 'fill-dog-far', body: 'fill-dog-body', head: 'fill-dog-head', ear: 'fill-dog-ear', dark: 'fill-dog-dark',
  };
  /** paw: where the fore paws end, rear: where the hind paws or the tail do, in cm, as the box was set */
  type Box = { x: number; w: number; top: number; bottom: number; paw: number; rear: number };

  let svg: SVGSVGElement | undefined = $state();
  let width = $state(800);
  let dragging = $state<string | null>(null);

  /** an outline as a smooth curve through its points, in cm */
  const path = (pts: Point[], k: number) => smoothPath(pts, ([x, y]) => [x * k, y * k]);
  /** a two-headed arrow centred on p along the axis, its size fixed on screen */
  function arrow(p: Point, a: Point, k: number): string {
    const L = px * 13, head = px * 5.5, wing = px * 4.5, n = [-a[1], a[0]];
    const c = [p[0] * k, p[1] * k];
    const end = (s: number) => {
      const e = [c[0] + a[0] * L * s, c[1] + a[1] * L * s];
      const b = [e[0] - a[0] * head * s, e[1] - a[1] * head * s];
      return `M${b[0] + n[0] * wing},${b[1] + n[1] * wing}L${e[0]},${e[1]}L${b[0] - n[0] * wing},${b[1] - n[1] * wing}`;
    };
    return `M${c[0] - a[0] * L},${c[1] - a[1] * L}L${c[0] + a[0] * L},${c[1] + a[1] * L}${end(1)}${end(-1)}`;
  }
  const line = (pts: Point[], k: number) => 'M' + pts.map(([x, y]) => `${x * k},${y * k}`).join('L');

  function extent(parts: [Part, Point[]][], k: number): [number, number, number] {
    let x0 = Infinity, x1 = -Infinity, y1 = 0;
    for (const [, p] of parts) for (const [x, y] of p) {
      x0 = Math.min(x0, x * k);
      x1 = Math.max(x1, x * k);
      y1 = Math.max(y1, y * k);
    }
    return [x0, x1, y1];
  }
  /** a ghost breed as reviewed last, or as it starts */
  const ghostShape = (id: string): Shape => editor.latest(id)?.shape ?? editor.start(id);
  const ghosts = $derived.by(() => {
    const d = editor.data;
    if (!d || !editor.show.ghosts) return [];
    return [d.largest, d.smallest].map((id) => ({
      id, k: ghostShape(id).size?.height ?? editor.byId[id].height_cm, parts: BS.build(ghostShape(id), editor.byId[id].ctx).parts,
    }));
  });
  // The reference photograph under the drawing, in cm: scaled from the breed standard's height (its frame) to the
  // drawing's, and slid so its front-most point meets the drawing's nose.
  const refAt = $derived.by(() => {
    const r = editor.ref, b = editor.built;
    if (!editor.show.refs || editor.hasRefs(editor.cur) === false || !r || !b) return null;
    const k = editor.k, s = k / r.back_cm;
    const nose = b.anchors.nose?.[0] ?? Math.max(...b.parts.flatMap(([, p]) => p.map(([x]) => x)));
    return { id: r.id, x: nose * k + (r.box.x - r.front) * s, y: r.box.y * s, w: r.box.w * s, h: r.box.h * s };
  });
  const startParts = $derived(editor.cur && editor.breed ? BS.build(editor.start(editor.cur), editor.breed.ctx).parts : []);
  const startK = $derived(editor.cur ? editor.start(editor.cur).size.height : 1);

  // The frame grows to keep the dog in view but does not shrink while you drag; it is set afresh on another breed.
  let box: Box | null = null;
  let boxKey = '';
  const view = $derived.by((): Box | null => {
    const b = editor.breed, built = editor.built;
    if (!b || !built) return null;
    const k = editor.k;
    const ra = refAt;
    const key = `${editor.cur}|${editor.show.ghosts}|${editor.reframe}|${ra?.id ?? ''}`;
    const [x0, x1, y1] = extent(built.parts, k);
    // held still while a handle is dragged (the dog may run past it then), so the pointer and the drawing stay together
    if (!box || key !== boxKey || (!dragging && (x0 < box.x || x1 > box.x + box.w || y1 > box.top))) {
      let [a, c, t] = extent(built.parts, k);
      const s = extent(startParts, startK);
      [a, c, t] = [Math.min(a, s[0]), Math.max(c, s[1]), Math.max(t, s[2])];
      if (ra) [a, c, t] = [Math.min(a, ra.x), Math.max(c, ra.x + ra.w), Math.max(t, ra.y + ra.h)];
      for (const g of ghosts) {
        const e = extent(g.parts, g.k);
        a = Math.min(a, e[0]);
        c = Math.max(c, e[1]);
        t = Math.max(t, e[2]);
      }
      const m = Math.max(c - a, t) * 0.12;
      const paw = Math.max(...built.regions.fore.flat().map((q) => q[0] * k));
      const rear = Math.min(...[...built.regions.hind, ...built.regions.tail].flat().map((q) => q[0] * k));
      box = { x: a - m, w: c - a + 2 * m, top: t + m, bottom: -m * 0.6, paw, rear };
      boxKey = key;
    }
    return box;
  });
  // Zoom and pan: a camera over the frame, in cm (y up). None: the whole frame, the dog fitted. It is let go on
  // another breed, or by fit (the toolbar's button, or a double click).
  type Cam = { x: number; top: number; w: number; h: number };
  let cam = $state<Cam | null>(null);
  const ZMIN = 0.5, ZMAX = 12;
  $effect(() => {
    void editor.cur;
    void editor.fitCount;
    cam = null;
  });
  // The drawing fills the stage; with no camera, the frame is fitted into the room beside (or above) the card, the
  // rest of the stage showing past it, so a zoomed drawing runs to the stage's edges, under the card.
  const vb = $derived.by((): Cam | null => {
    if (!view) return null;
    if (cam) return cam;
    const W = Math.max(svgW, 1), H = Math.max(svgH, 1), vh = view.top - view.bottom;
    const Wi = Math.max(W - fitted.near, 1), Hi = Math.max(H - fitted.bottom, 1);
    const s = Math.min(Wi / view.w, Hi / vh), w = W / s, h = H / s;
    return { x: onRight ? view.x : view.x + view.w - w, top: view.top + (Hi / s - vh) / 2, w, h };
  });
  $effect(() => {
    editor.zoomed = cam !== null;
  });
  // one screen pixel in the drawing's units: the drawing is scaled to fit, so the tighter of width and height decides
  const px = $derived(vb ? Math.max(vb.w / Math.max(svgW, 1), vb.h / Math.max(svgH, 1)) : 1);
  const rows = $derived.by(() => {
    if (!vb) return [];
    const out = [];
    for (let y = Math.max(10, Math.ceil((vb.top - vb.h) / 10) * 10); y < vb.top; y += 10) out.push(y);
    return out;
  });
  const cols = $derived.by(() => {
    if (!vb) return [];
    const out = [];
    for (let x = Math.ceil(vb.x / 10) * 10; x < vb.x + vb.w; x += 10) out.push(x);
    return out;
  });
  /** the camera zoomed by f about q (a point of the drawing, in the svg's own units, y down) */
  function zoomedAbout(c: Cam, q: { x: number; y: number }, f: number): Cam {
    if (!view) return c;
    const z = view.w / c.w, z1 = Math.min(ZMAX, Math.max(ZMIN, z * f));
    f = z1 / z;
    const minY = -c.top, x = q.x - (q.x - c.x) / f, y = q.y - (q.y - minY) / f;
    return { x, top: -y, w: c.w / f, h: c.h / f };
  }
  /** the camera moved so the drawing follows the fingers by (dx, dy) screen pixels */
  function panned(c: Cam, dx: number, dy: number): Cam {
    const p = Math.max(c.w / Math.max(svgW, 1), c.h / Math.max(svgH, 1));
    return { ...c, x: c.x - dx * p, top: c.top + dy * p };
  }
  /** a screen point in the svg's own units */
  function svgPoint(cx: number, cy: number): { x: number; y: number } {
    const pt = svg!.createSVGPoint();
    pt.x = cx;
    pt.y = cy;
    const q = pt.matrixTransform(svg!.getScreenCTM()!.inverse());
    return { x: q.x, y: q.y };
  }
  const hs = $derived(editor.built && editor.show.joints ? BS.handles(editor.built) : []);
  // the height scale, at the drawing's left edge: the withers (the height), and where the body meets the legs, the
  // brisket in front and the loin behind; dragging those two refits the legs to the ground
  const lv = $derived(editor.built ? BS.levels(editor.built) : null);
  // on the side away from the card, so it never covers the scale
  const xs = $derived(vb ? (onRight ? vb.x + 20 * px : vb.x + vb.w - 20 * px) : 0);
  const scaleHandles = $derived.by(() => {
    if (!lv || !editor.built) return [];
    const k = editor.k, a = editor.built.anchors, cm = (y: number) => `${(y * k).toFixed(1)} cm`;
    return [
      { id: 'scale-height' as const, y: 1, to: null, label: 'Withers: the height', text: [`${k.toFixed(1)} cm at the withers`] },
      { id: 'scale-brisket' as const, y: lv.brisket, to: a.brisket[0], label: 'Brisket: where the fore leg leaves the body; the legs refit',
        text: [`Brisket ${cm(lv.brisket)}`, `legs ${Math.round(lv.brisket * 100)}% of the height`] },
      { id: 'scale-loin' as const, y: lv.loin, to: a.loin[0], label: 'Loin: where the hind leg leaves the body; the legs refit',
        text: [`Loin ${cm(lv.loin)}`] },
    ];
  });
  const isScale = (n: string | null): n is ScaleHandle => !!n && n.startsWith('scale-');
  let scaleOff = 0;

  /** where the pointer is in the drawing, in cm */
  function pointerCm(e: PointerEvent): [number, number] {
    const pt = svg!.createSVGPoint();
    pt.x = e.clientX;
    pt.y = e.clientY;
    const q = pt.matrixTransform(svg!.getScreenCTM()!.inverse());
    return [q.x, -q.y];
  }
  function pointer(e: PointerEvent): [number, number] {
    const pt = svg!.createSVGPoint();
    pt.x = e.clientX;
    pt.y = e.clientY;
    const q = pt.matrixTransform(svg!.getScreenCTM()!.inverse());
    const k = editor.k;
    return [q.x / k, -q.y / k];
  }
  // the dragged handle's reach, worked out once as the drag starts (it depends only on the other values)
  let range = $state<ReturnType<typeof BS.handleRange> | null>(null);
  const grabbed = $derived(dragging ? BS.HANDLES.find((h) => h.id === dragging) ?? null : null);
  const specOf = ([g, k]: [string, string]) => BS.PARAMS.find((x) => x[0] === g && x[1] === k)!;
  /** a value as the panel shows it: lengths in cm, angles in degrees */
  function value(spec: Param, v: number): string {
    const unit = spec[6];
    if (unit === 'H') return `${(v * editor.k).toFixed(1)} cm`;
    if (unit === 'deg') return `${v.toFixed(0)}°`;
    if (unit === 'x') return `${v.toFixed(2)}×`;
    return v.toFixed(2);
  }
  const reading = $derived(
    grabbed && editor.shape
      ? grabbed.params.map(([g, k]) => { const sp = specOf([g, k]); return `${sp[2]} ${value(sp, (editor.shape![g] as Record<string, number>)[k])}`; })
      : [],
  );
  const dragged = $derived(dragging ? hs.find((h) => h.id === dragging) ?? null : null);

  // press and hold the tail or a leg: a menu of what fits it there
  const HOLD_MS = 450;
  let stage: HTMLDivElement | undefined = $state();
  let height = $state(600);
  let pressing = $state<{ x: number; y: number } | null>(null);
  let menu = $state<{ what: 'tail' | 'fore' | 'hind'; x: number; y: number } | null>(null);
  let timer: ReturnType<typeof setTimeout> | null = null;
  const inside = (p: Point, poly: Point[]) => {
    let hit = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const [xi, yi] = poly[i], [xj, yj] = poly[j];
      if (yi > p[1] !== yj > p[1] && p[0] < ((xj - xi) * (p[1] - yi)) / (yj - yi) + xi) hit = !hit;
    }
    return hit;
  };
  function partAt(p: Point): 'tail' | 'fore' | 'hind' | null {
    const r = editor.built?.regions;
    if (!r) return null;
    for (const what of ['fore', 'hind', 'tail'] as const) if (r[what].some((poly) => inside(p, poly))) return what;
    return null;
  }
  // A press takes the handle nearest it within reach (a finger's reach is wide), the nearest winning where reaches
  // overlap, so handles stay easy to catch however close they sit and whatever is drawn over them; a press near none
  // goes to the drawing. Hovering with a mouse lights the handle it would take, and names it.
  const REACH: Record<string, number> = { touch: 34, pen: 24, mouse: 16 };
  let hovering = $state(false);
  const hotLabel = $derived.by(() => {
    if (!hovering || !editor.hot || dragging) return null;
    const el = svg?.querySelector(`[data-handle="${editor.hot}"]`);
    return el ? { p: [+el.getAttribute('cx')! / editor.k, +el.getAttribute('cy')! / editor.k] as Point, text: el.getAttribute('data-label') ?? '' } : null;
  });
  function nearest(e: PointerEvent | MouseEvent): string | null {
    if (!svg || !editor.show.joints) return null;
    const at = pointer(e as PointerEvent), k = editor.k;
    let best: string | null = null, bd = ((REACH[(e as PointerEvent).pointerType] ?? 16) * px) / k;
    const take = (id: string, p: Point) => {
      const d = Math.hypot(p[0] - at[0], p[1] - at[1]);
      if (d < bd) [bd, best] = [d, id];
    };
    for (const h of hs) take(h.id, h.point);
    for (const sh of scaleHandles) take(sh.id, [xs / k, sh.y]);
    if (kindAt && tailGlyph) take('tail-kind', kindAt);
    return best;
  }
  function hover(e: PointerEvent) {
    const n = nearest(e);
    if (n) [editor.hot, hovering] = [n, true];
    else if (hovering) [editor.hot, hovering] = [null, false];
  }
  function press(e: PointerEvent) {
    if (dragging) return;
    const n = touches.size || (e.pointerType === 'mouse' && e.button !== 0) || space ? null : nearest(e);
    if (n) grab(e, n);
    else down(e);
  }

  // The fingers (or the mouse) on the drawing but not on a handle. Two fingers pan and pinch; one finger, or the left
  // button, never pans (a press that just misses a handle must not move the view): it can only be held for the
  // part's menu. The middle button, or the left with Space held, pans alone, as a trackpad's scroll does.
  const touches = new Map<number, { x: number; y: number }>();
  let solo = false;
  let space = $state(false);
  const typing = (e: Event) => e.target instanceof HTMLTextAreaElement || e.target instanceof HTMLInputElement;
  function keys(e: KeyboardEvent) {
    if (e.code !== 'Space' || typing(e)) return;
    space = e.type === 'keydown';
    if (space && !(e.target instanceof HTMLButtonElement)) e.preventDefault();   // a focused button still presses
  }
  let gesture: { cam: Cam; mid: { x: number; y: number }; dist: number; q: { x: number; y: number } } | null = null;
  let panning = $state(false);
  function baseline() {
    const ps = [...touches.values()];
    if (!ps.length || !vb) return (gesture = null);
    const mid = { x: ps.reduce((a, p) => a + p.x, 0) / ps.length, y: ps.reduce((a, p) => a + p.y, 0) / ps.length };
    const dist = ps.length > 1 ? Math.hypot(ps[0].x - ps[1].x, ps[0].y - ps[1].y) : 0;
    gesture = { cam: { ...vb }, mid, dist, q: svgPoint(mid.x, mid.y) };
  }
  function down(e: PointerEvent) {
    const mouse = e.pointerType === 'mouse';
    if (dragging || (mouse && e.button !== 0 && e.button !== 1)) return;
    solo = mouse && (e.button === 1 || space);
    if (e.button === 1) e.preventDefault();                  // no autoscroll
    touches.set(e.pointerId, { x: e.clientX, y: e.clientY });
    svg?.setPointerCapture(e.pointerId);
    if (touches.size > 1 || solo) holdEnd();
    else holdStart(e);
    baseline();
  }
  function gestureMove(e: PointerEvent): boolean {
    if (!touches.has(e.pointerId) || !gesture || (touches.size < 2 && !solo)) return false;
    touches.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const ps = [...touches.values()];
    const mid = { x: ps.reduce((a, p) => a + p.x, 0) / ps.length, y: ps.reduce((a, p) => a + p.y, 0) / ps.length };
    const dx = mid.x - gesture.mid.x, dy = mid.y - gesture.mid.y;
    if (ps.length > 1 && gesture.dist > 0) {
      const f = Math.hypot(ps[0].x - ps[1].x, ps[0].y - ps[1].y) / gesture.dist;
      cam = panned(zoomedAbout(gesture.cam, gesture.q, f), dx, dy);
      panning = true;
    } else if (solo && (panning || Math.hypot(dx, dy) > 6)) {
      holdEnd();
      cam = panned(gesture.cam, dx, dy);
      panning = true;
    }
    return true;
  }
  function up(e: PointerEvent) {
    if (!touches.delete(e.pointerId)) return;
    if (touches.size) baseline();
    else {
      gesture = null;
      panning = false;
      solo = false;
    }
  }
  // the trackpad: pinching (or Ctrl or Cmd with the wheel) zooms about the pointer, scrolling pans
  function wheel(e: WheelEvent) {
    if (!vb || !svg) return;
    e.preventDefault();
    const unit = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? svgH : 1;
    if (e.ctrlKey || e.metaKey) cam = zoomedAbout(vb, svgPoint(e.clientX, e.clientY), Math.exp(-e.deltaY * unit * 0.01));
    else cam = panned(vb, -e.deltaX * unit, -e.deltaY * unit);
  }
  // Safari's own pinch (a Mac trackpad); on a tablet the fingers are already followed, so it is only kept from
  // zooming the page
  let gScale = 1, gAt = { x: 0, y: 0 };
  function gestureStart(e: Event) {
    e.preventDefault();
    gScale = 1;
    const g = e as unknown as { clientX: number; clientY: number };
    gAt = { x: g.clientX, y: g.clientY };
  }
  function gestureChange(e: Event) {
    e.preventDefault();
    const s = (e as unknown as { scale: number }).scale;
    if (touches.size > 1 || !vb || !svg) return;
    cam = zoomedAbout(vb, svgPoint(gAt.x, gAt.y), s / gScale);
    gScale = s;
  }
  $effect(() => {
    const el = stage;
    if (!el) return;
    const opts = { passive: false } as const, stop = (e: Event) => e.preventDefault();
    el.addEventListener('gesturestart', gestureStart, opts);
    el.addEventListener('gesturechange', gestureChange, opts);
    el.addEventListener('gestureend', stop, opts);
    return () => {
      el.removeEventListener('gesturestart', gestureStart);
      el.removeEventListener('gesturechange', gestureChange);
      el.removeEventListener('gestureend', stop);
    };
  });
  // on the drawing only, so the card's lists still scroll
  $effect(() => {
    const el = svg;
    if (!el) return;
    el.addEventListener('wheel', wheel, { passive: false });
    return () => el.removeEventListener('wheel', wheel);
  });

  function holdStart(e: PointerEvent) {
    if (dragging || e.button !== 0) return;
    const what = partAt(pointer(e));
    if (!what || !stage) return;
    const box = stage.getBoundingClientRect();
    const at = { x: e.clientX - box.left, y: e.clientY - box.top };
    pressing = at;
    timer = setTimeout(() => {
      pressing = null;
      menu = { what, ...at };
    }, HOLD_MS);
  }
  function holdEnd() {
    if (timer) clearTimeout(timer);
    timer = null;
    pressing = null;
  }
  function holdMove(e: PointerEvent) {
    if (!pressing || !stage) return;
    const box = stage.getBoundingClientRect();
    if (Math.hypot(e.clientX - box.left - pressing.x, e.clientY - box.top - pressing.y) > 6) holdEnd();
  }

  // a drag moves the handle's anchor (a width's edge, for a grip drawn on its centre line) by as much as the pointer
  // moves from where it caught the handle, so nothing jumps
  let offset: Point = [0, 0];

  // the tail's kind: pressing its slider opens the strip of kinds above it; dragging sideways moves along the strip
  // (the kind over the finger is chosen), letting go keeps it; a tap leaves the strip open to tap a kind
  let kindDrag: { x0: number; moved: boolean } | null = null;
  let strip = $state<{ x: number; y: number; open: boolean } | null>(null);
  let stripEl: HTMLDivElement | undefined = $state();
  // wedge to oblong the same way: a card above its handle with the trunk at each end and a slider between
  let slider = $state<{ x: number; y: number; open: boolean } | null>(null);
  let track: HTMLInputElement | undefined = $state();
  /** a press on one of the two shape handles: where its card goes, and the drag that follows it */
  function popAt(e: PointerEvent, name: string) {
    kindDrag = { x0: e.clientX, moved: false };
    const el = svg!.querySelector(`[data-handle="${name}"]`)!;
    const r = el.getBoundingClientRect(), sr = stage!.getBoundingClientRect();
    return { x: r.left + r.width / 2 - sr.left, y: r.top + r.height / 2 - sr.top, open: false };
  }
  const kindAt = $derived(editor.built?.grips.tailKind?.point ?? null);
  /** the tail as it is, fitted into a small box, in screen pixels about the glyph's middle (y down) */
  const tailGlyph = $derived.by(() => {
    const poly = editor.built?.regions.tail[0];
    if (!poly?.length) return '';
    const xs = poly.map((q) => q[0]), ys = poly.map((q) => q[1]);
    const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    const sc = Math.min(20 / Math.max(x1 - x0, 1e-6), 14 / Math.max(y1 - y0, 1e-6));
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    return smoothPath(poly, ([x, y]) => [(x - cx) * sc, -(y - cy) * sc]);
  });
  /** wedge to oblong as a small trunk, the rump on the left: the rear's depth follows the value (y down) */
  const inflateGlyph = (i: number) => `M-9,-6L9,-6L9,6L-9,${(-3 + 9 * i).toFixed(2)}Z`;
  /** roundness as a corner, the sign of a corner radius: square at 0, a quarter circle at 1 (y down) */
  const roundGlyph = (v: number) => {
    const r = 0.5 + 11.5 * v;
    return `M-6,7V${(-5 + r).toFixed(2)}A${r.toFixed(2)},${r.toFixed(2)} 0 0 1 ${(-6 + r).toFixed(2)},-6H7V7Z`;
  };

  function grab(e: PointerEvent, name: string) {
    e.stopPropagation();
    dragging = name;
    if (name === 'tail-kind' || name === 'inflate') {
      if (name === 'tail-kind') strip = popAt(e, name);
      else slider = popAt(e, name);
      range = null;
      svg?.setPointerCapture(e.pointerId);
      e.preventDefault();
      return;
    }
    if (isScale(name)) {
      const sh = scaleHandles.find((x) => x.id === name)!;
      scaleOff = sh.y * editor.k - pointerCm(e)[1];
      range = null;
      svg?.setPointerCapture(e.pointerId);
      e.preventDefault();
      return;
    }
    const h = hs.find((x) => x.id === name), at = pointer(e);
    offset = h ? [h.anchor[0] - at[0], h.anchor[1] - at[1]] : [0, 0];
    range = editor.shape && editor.breed ? BS.handleRange($state.snapshot(editor.shape) as Shape, editor.breed.ctx, name) : null;
    svg?.setPointerCapture(e.pointerId);
    e.preventDefault();
  }
  const move = (e: PointerEvent) => {
    if (!dragging && e.pointerType === 'mouse' && !e.buttons) hover(e);
    if (!dragging && gestureMove(e)) return;
    holdMove(e);
    if (dragging === 'tail-kind' && kindDrag) {
      if (Math.abs(e.clientX - kindDrag.x0) > 6) kindDrag.moved = true;
      const cells = kindDrag.moved && stripEl ? [...stripEl.querySelectorAll('[role="option"]')] : [];
      if (cells.length) {
        const mid = (c: Element) => { const r = c.getBoundingClientRect(); return r.left + r.width / 2; };
        const i = cells.reduce((b, c, j) => (Math.abs(mid(c) - e.clientX) < Math.abs(mid(cells[b]) - e.clientX) ? j : b), 0);
        if (BS.TAILS[i] !== editor.shape?.tail.kind) editor.setTail(BS.TAILS[i]);
      }
    } else if (dragging === 'inflate' && kindDrag) {
      if (Math.abs(e.clientX - kindDrag.x0) > 6) kindDrag.moved = true;
      if (kindDrag.moved && track) {
        const r = track.getBoundingClientRect();
        editor.set('trunk', 'inflate', Math.round(Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) * 100) / 100);
      }
    } else if (isScale(dragging)) editor.dragScale(dragging, pointerCm(e)[1] + scaleOff);
    else if (dragging) {
      const at = pointer(e);
      editor.drag(dragging, [at[0] + offset[0], at[1] + offset[1]]);
    }
  };
  const drop = (e: PointerEvent) => {
    up(e);
    holdEnd();
    if (dragging === 'tail-kind' && strip) strip = kindDrag?.moved ? null : { ...strip, open: true };
    if (dragging === 'inflate' && slider) slider = kindDrag?.moved ? null : { ...slider, open: true };
    dragging = null;
    kindDrag = null;
    range = null;
    editor.hot = null;
  };
</script>

<svelte:window onkeydown={keys} onkeyup={keys} onblur={() => (space = false)} />

{#snippet glyphBox(p: Point, k: number, on: boolean, d: string)}
  <!-- a shape handle: a small picture of its value between two chevrons, its size fixed on screen -->
  <g transform="translate({p[0] * k},{p[1] * k}) scale({px},{-px})" class="pointer-events-none">
    <rect x="-21" y="-12" width="42" height="24" rx="6" stroke-width={on ? 2.2 : 1.6} class="fill-paper stroke-pick" />
    <path d="M-18,0L-14.5,-3.5V3.5Z M18,0L14.5,-3.5V3.5Z" class="fill-pick" />
    <path d={d} class={on ? 'fill-pick' : 'fill-pick/80'} />
  </g>
{/snippet}

{#snippet handle(p: Point, name: string, label: string, k: number, axis?: Point, glyph?: string)}
  {const on = $derived(dragging === name || editor.hot === name)}
  {#if glyph}
    {@render glyphBox(p, k, on, glyph)}
  {:else if axis}
    <!-- a grip: a two-headed arrow across the feature, pulled along it -->
    {const d = $derived(arrow(p, axis, k))}
    <path d={d} fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width={px * 7} class="pointer-events-none stroke-paper" />
    <path d={d} fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width={px * (on ? 3.2 : 2.4)}
      class="pointer-events-none stroke-pick" />
  {:else if name === 'head-pivot'}
    <!-- a pivot: a ring with a cross through it, what the head turns about -->
    {const r = $derived(px * (on ? 9.5 : 8))}
    <circle cx={p[0] * k} cy={p[1] * k} r={r} stroke-width={px * 2}
      class="pointer-events-none stroke-pick {on ? 'fill-pick/25' : 'fill-paper/80'}" />
    <path d="M{p[0] * k - r * 1.45},{p[1] * k}H{p[0] * k + r * 1.45}M{p[0] * k},{p[1] * k - r * 1.45}V{p[1] * k + r * 1.45}"
      stroke-width={px * 1.6} class="pointer-events-none stroke-pick" />
    <circle cx={p[0] * k} cy={p[1] * k} r={px * 2} class="pointer-events-none fill-pick" />
  {:else}
    <circle cx={p[0] * k} cy={p[1] * k} r={px * (on ? 8.5 : 6.5)} stroke-width={px * 2}
      class="pointer-events-none stroke-pick {on ? 'fill-pick' : 'fill-paper'}" />
  {/if}
  <!-- where the handle is, for its card and for tests; the drawing finds the handle nearest a press itself (`nearest`) -->
  <circle data-handle={name} data-label={label} cx={p[0] * k} cy={p[1] * k} r={px * 6} class="pointer-events-none fill-transparent" />
{/snippet}

{#snippet tag(p: Point, lines: string[], k: number, anchor: 'start' | 'end' = 'start', dx = 14, dy = 14, strong = false)}
  <text
    y={-(p[1] * k) - dy * px}
    transform="scale(1,-1)"
    font-size={12 * px}
    text-anchor={anchor}
    stroke-width={px * 4}
    paint-order="stroke"
    class="pointer-events-none stroke-paper {strong ? 'fill-ink font-bold' : 'fill-muted'}"
  >{#each lines as t, i (i)}<tspan x={p[0] * k + dx * px} dy={i ? 15 * px : 0}>{t}</tspan>{/each}</text>
{/snippet}

{#snippet reach(k: number)}
  {#if dragging && range}
    <!-- where the dragged handle can go: its path or region over its values' whole ranges -->
    {#if range.outline}
      <path d={path(range.outline, k)} stroke-width={px * 1.2} stroke-dasharray="{px * 4} {px * 3}" class="pointer-events-none fill-pick/5 stroke-pick/50" />
    {/if}
    {#each range.paths as q, i (i)}
      <path d={line(q, k)} fill="none" stroke-width={px * 1.5} stroke-dasharray="{px * 4} {px * 3}" class="pointer-events-none stroke-pick/60" />
    {/each}
    {#if range.ends && grabbed}
      {const spec = $derived(specOf(grabbed.params[0]))}
      {#each range.ends as q, i (i)}
        <!-- each end's label pushed outward, away from the other end -->
        {const o = $derived(range.ends[1 - i])}
        {const out = $derived(Math.hypot(q[0] - o[0], q[1] - o[1]) > 1e-6 ? [(q[0] - o[0]), (q[1] - o[1])] : [1, 0])}
        {const u = $derived([out[0] / Math.hypot(out[0], out[1]), out[1] / Math.hypot(out[0], out[1])])}
        <circle cx={q[0] * k} cy={q[1] * k} r={px * 3.5} class="pointer-events-none fill-pick/60" />
        {@render tag(q, [`${i ? 'most' : 'least'} ${value(spec, spec[i ? 4 : 3])}`], k, u[0] < -0.3 ? 'end' : 'start',
          u[0] * 12 + (Math.abs(u[0]) <= 0.3 ? -20 : 0), u[1] * 12 - 4)}
      {/each}
    {/if}
  {/if}
{/snippet}

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div class="no-select relative min-h-0 flex-1 border-t border-line" bind:clientWidth={width} bind:clientHeight={height} bind:this={stage}
  onselectstart={(e) => !(e.target instanceof HTMLTextAreaElement || e.target instanceof HTMLInputElement) && e.preventDefault()}>
  <div class="absolute inset-0" bind:clientWidth={svgW} bind:clientHeight={svgH}>
  {#if view && editor.breed && editor.built}
    {const k = $derived(editor.k)}
    {const built = $derived(editor.built)}
    <svg
      bind:this={svg}
      class="block h-full w-full touch-none select-none {panning || dragging ? 'cursor-grabbing' : space || hovering ? 'cursor-grab' : ''}"
      viewBox="{vb!.x} {-vb!.top} {vb!.w} {vb!.h}"
      preserveAspectRatio="xMinYMin meet"
      onpointerdown={press}
      ondblclick={(e) => !nearest(e) && editor.fit()}
      onpointermove={move}
      onpointerleave={() => !dragging && hovering && ((editor.hot = null), (hovering = false))}
      oncontextmenu={(e) => e.preventDefault()}
      onpointerup={drop}
      onpointercancel={drop}
      role="img"
      aria-label="{editor.breed.label} from the side"
    >
      <g transform="scale(1,-1)">
        {#each rows as y (y)}
          <line x1={vb!.x} x2={vb!.x + vb!.w} y1={y} y2={y} stroke-width={px} class={y % 50 ? 'stroke-grid' : 'stroke-line'} />
          {#if y % 50 === 0}
            <text x={vb!.x + 30 * px} y={-y - 4 * px} font-size={11 * px} class="fill-faint" transform="scale(1,-1)">{y} cm</text>
          {/if}
        {/each}
        {#each cols as x (x)}
          <line x1={x} x2={x} y1={Math.max(0, vb!.top - vb!.h)} y2={vb!.top} stroke-width={px} class="stroke-grid/60" />
        {/each}
        {#each ghosts as g (g.id)}
          {#each g.parts as [part, p], i (i)}
            {#if part !== 'far' && part !== 'ear' && part !== 'dark'}<path d={path(p, g.k)} class="fill-dog-ghost" />{/if}
          {/each}
        {/each}
        {#if refAt}
          <!-- the reference photograph, under everything drawn: noses together, the ground on the ground -->
          <image href="/api/references/{editor.cur}/{refAt.id}.webp" x={refAt.x} y={-(refAt.y + refAt.h)}
            width={refAt.w} height={refAt.h} preserveAspectRatio="none" transform="scale(1,-1)" class="pointer-events-none" />
        {/if}
        {#if editor.show.start}
          {#each startParts as [part, p], i (i)}
            {#if part !== 'far'}<path d={path(p, startK)} class="fill-dog-start" />{/if}
          {/each}
        {/if}
        <g opacity={refAt ? editor.shapeOpacity : 1}>
          {#each built.parts as [part, p], i (i)}
            <path d={path(p, k)} class={FILL[part]} />
          {/each}
        </g>
        <line x1={vb!.x} x2={vb!.x + vb!.w} y1={0} y2={0} stroke-width={1.5 * px} class="stroke-faint" />
        {#if editor.show.joints}
          {#each ['fore', 'hind'] as const as leg (leg)}
            <path d={line(built.joints[leg], k)} fill="none" stroke-width={px} class="stroke-pick opacity-60" />
          {/each}
          {@render reach(k)}
          {#each hs as h (h.id)}
            {@render handle(h.point, h.id, h.label, k, h.axis, !editor.shape ? undefined : h.glyph === 'inflate' ? inflateGlyph(editor.shape.trunk.inflate) : h.glyph === 'round' ? roundGlyph(editor.shape.trunk.round) : undefined)}
          {/each}
          {#if kindAt && tailGlyph}
            {@render handle(kindAt, 'tail-kind', 'Tail shape: press to see the kinds, drag along them', k, [1, 0], tailGlyph)}
          {/if}
          <!-- the height scale -->
          <line x1={xs} x2={xs} y1={0} y2={k} stroke-width={px * 2} class="pointer-events-none stroke-pick/50" />
          {#each scaleHandles as sh (sh.id)}
            {const on = $derived(dragging === sh.id || editor.hot === sh.id)}
            {#if sh.to !== null}
              <line x1={xs} x2={sh.to * k} y1={sh.y * k} y2={sh.y * k} stroke-width={px * (on ? 1.5 : 1)}
                stroke-dasharray="{px * 4} {px * 3}" class="pointer-events-none {on ? 'stroke-pick' : 'stroke-pick/35'}" />
            {/if}
            {@render handle([xs / k, sh.y], sh.id, sh.label, k)}
            {#if on}{@render tag([xs / k, sh.y], sh.text, k, onRight ? 'start' : 'end', onRight ? 14 : -14, sh.id === 'scale-height' ? 8 : -4, on)}{/if}
          {/each}
          {#if hotLabel}{@render tag(hotLabel.p, [hotLabel.text], k)}{/if}
          {#if dragged && reading.length && dragged.glyph !== 'inflate'}
            <!-- the values as they change, on whichever side of the handle has room -->
            {const left = $derived(dragged.point[0] * k > vb!.x + vb!.w * 0.55)}
            {@render tag(dragged.point, reading, k, left ? 'end' : 'start', left ? -18 : 18, 24 + 15 * (reading.length - 1), true)}
          {/if}
        {/if}
      </g>
    </svg>
  {/if}
  </div>
  {#if pressing}
    <!-- a ring that fills while the press is held -->
    <div class="pointer-events-none absolute h-9 w-9 -translate-x-1/2 -translate-y-1/2 animate-hold rounded-full border-2 border-pick"
      style:left="{pressing.x}px" style:top="{pressing.y}px"></div>
  {/if}
  {@render children?.()}
  {#if strip}
    <KindStrip x={strip.x} y={strip.y} bounds={{ w: width, h: height }} open={strip.open} bind:el={stripEl} onclose={() => (strip = null)} />
  {/if}
  {#if slider}
    <ShapeSlider x={slider.x} y={slider.y} bounds={{ w: width, h: height }} open={slider.open} bind:track onclose={() => (slider = null)} />
  {/if}
  {#if menu}
    <PressMenu what={menu.what} x={menu.x} y={menu.y} bounds={{ w: width, h: height }} onclose={() => (menu = null)} />
  {/if}
</div>
