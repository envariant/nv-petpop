<script lang="ts">
  /** The dog to scale in cm on a 10 cm grid, as the contact sheets draw it, with handles to drag. */
  import * as BS from '@petpop/body-shape';
  import type { Param, Part, Point, Shape } from '@petpop/body-shape';
  import { editor, type ScaleHandle } from '../lib/editor.svelte';
  import PressMenu from './PressMenu.svelte';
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

  const path = (pts: Point[], k: number) => 'M' + pts.map(([x, y]) => `${(x * k).toFixed(2)},${(y * k).toFixed(2)}`).join('L') + 'Z';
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
  const startParts = $derived(editor.cur && editor.breed ? BS.build(editor.start(editor.cur), editor.breed.ctx).parts : []);
  const startK = $derived(editor.cur ? editor.start(editor.cur).size.height : 1);

  // The frame grows to keep the dog in view but does not shrink while you drag; it is set afresh on another breed.
  let box: Box | null = null;
  let boxKey = '';
  const view = $derived.by((): Box | null => {
    const b = editor.breed, built = editor.built;
    if (!b || !built) return null;
    const k = editor.k;
    const key = `${editor.cur}|${editor.show.ghosts}|${editor.reframe}`;
    const [x0, x1, y1] = extent(built.parts, k);
    // held still while a handle is dragged (the dog may run past it then), so the pointer and the drawing stay together
    if (!box || key !== boxKey || (!dragging && (x0 < box.x || x1 > box.x + box.w || y1 > box.top))) {
      let [a, c, t] = extent(built.parts, k);
      const s = extent(startParts, startK);
      [a, c, t] = [Math.min(a, s[0]), Math.max(c, s[1]), Math.max(t, s[2])];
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
  // one screen pixel in the drawing's units: the drawing is scaled to fit, so the tighter of width and height decides
  const px = $derived(view ? Math.max(view.w / Math.max(svgW, 1), (view.top - view.bottom) / Math.max(svgH, 1)) : 1);
  const rows = $derived(view ? Array.from({ length: Math.max(0, Math.ceil(view.top / 10) - 1) }, (_, i) => (i + 1) * 10) : []);
  const cols = $derived.by(() => {
    if (!view) return [];
    const out = [];
    for (let x = Math.ceil(view.x / 10) * 10; x < view.x + view.w; x += 10) out.push(x);
    return out;
  });
  const hs = $derived(editor.built && editor.show.joints ? BS.handles(editor.built) : []);
  // the height scale, at the drawing's left edge: the withers (the height), and where the body meets the legs, the
  // brisket in front and the loin behind; dragging those two refits the legs to the ground
  const lv = $derived(editor.built ? BS.levels(editor.built) : null);
  // on the side away from the card, so it never covers the scale
  const xs = $derived(view ? (onRight ? view.x + 20 * px : view.x + view.w - 20 * px) : 0);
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

  function grab(e: PointerEvent, name: string) {
    e.stopPropagation();
    dragging = name;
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
    holdMove(e);
    if (isScale(dragging)) editor.dragScale(dragging, pointerCm(e)[1] + scaleOff);
    else if (dragging) {
      const at = pointer(e);
      editor.drag(dragging, [at[0] + offset[0], at[1] + offset[1]]);
    }
  };
  const drop = () => {
    holdEnd();
    dragging = null;
    range = null;
    editor.hot = null;
  };
</script>

{#snippet handle(p: Point, name: string, label: string, k: number, axis?: Point)}
  {const on = $derived(dragging === name || editor.hot === name)}
  {#if axis}
    <!-- a grip: a two-headed arrow across the feature, pulled along it -->
    {const d = $derived(arrow(p, axis, k))}
    <path d={d} fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width={px * 7} class="pointer-events-none stroke-paper" />
    <path d={d} fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width={px * (on ? 3.2 : 2.4)}
      class="pointer-events-none stroke-pick" />
  {:else}
    <circle cx={p[0] * k} cy={p[1] * k} r={px * (on ? 8.5 : 6.5)} stroke-width={px * 2}
      class="pointer-events-none stroke-pick {on ? 'fill-pick' : 'fill-paper'}" />
  {/if}
  <!-- the part that takes the pointer: larger than what is drawn, so a handle is easy to catch -->
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <circle
    data-handle={name}
    cx={p[0] * k}
    cy={p[1] * k}
    r={px * (axis ? 17 : 13)}
    class="fill-transparent {axis ? 'cursor-move' : 'cursor-grab'}"
    onpointerdown={(e) => grab(e, name)}
    onpointerenter={() => (editor.hot = name)}
    onpointerleave={() => editor.hot === name && !dragging && (editor.hot = null)}
  ><title>{label}</title></circle>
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

<div class="relative min-h-0 flex-1 border-t border-line" bind:clientWidth={width} bind:clientHeight={height} bind:this={stage}>
  <div class="absolute top-0 transition-[left,right,bottom] duration-200" style:left="{onRight ? 0 : fitted.near}px"
    style:right="{onRight ? fitted.near : 0}px" style:bottom="{fitted.bottom}px"
    bind:clientWidth={svgW} bind:clientHeight={svgH}>
  {#if view && editor.breed && editor.built}
    {const k = $derived(editor.k)}
    {const built = $derived(editor.built)}
    <svg
      bind:this={svg}
      class="block h-full w-full touch-none select-none"
      viewBox="{view.x} {-view.top} {view.w} {view.top - view.bottom}"
      preserveAspectRatio={onRight ? 'xMinYMid meet' : 'xMaxYMid meet'}
      onpointerdown={holdStart}
      onpointermove={move}
      oncontextmenu={(e) => e.preventDefault()}
      onpointerup={drop}
      onpointercancel={drop}
      role="img"
      aria-label="{editor.breed.label} from the side"
    >
      <g transform="scale(1,-1)">
        {#each rows as y (y)}
          <line x1={view.x} x2={view.x + view.w} y1={y} y2={y} stroke-width={px} class={y % 50 ? 'stroke-grid' : 'stroke-line'} />
          {#if y % 50 === 0}
            <text x={view.x + 30 * px} y={-y - 4 * px} font-size={11 * px} class="fill-faint" transform="scale(1,-1)">{y} cm</text>
          {/if}
        {/each}
        {#each cols as x (x)}
          <line x1={x} x2={x} y1={0} y2={view.top} stroke-width={px} class="stroke-grid/60" />
        {/each}
        {#each ghosts as g (g.id)}
          {#each g.parts as [part, p], i (i)}
            {#if part !== 'far' && part !== 'ear' && part !== 'dark'}<path d={path(p, g.k)} class="fill-dog-ghost" />{/if}
          {/each}
        {/each}
        {#if editor.show.start}
          {#each startParts as [part, p], i (i)}
            {#if part !== 'far'}<path d={path(p, startK)} class="fill-dog-start" />{/if}
          {/each}
        {/if}
        {#each built.parts as [part, p], i (i)}
          <path d={path(p, k)} class={FILL[part]} />
        {/each}
        <line x1={view.x} x2={view.x + view.w} y1={0} y2={0} stroke-width={1.5 * px} class="stroke-faint" />
        {#if editor.show.joints}
          {#each ['fore', 'hind'] as const as leg (leg)}
            <path d={line(built.joints[leg], k)} fill="none" stroke-width={px} class="stroke-pick opacity-60" />
          {/each}
          {@render reach(k)}
          {#each hs as h (h.id)}{@render handle(h.point, h.id, h.label, k, h.axis)}{/each}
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
          {#if dragged && reading.length}
            <!-- the values as they change, on whichever side of the handle has room -->
            {const left = $derived(dragged.point[0] * k > view.x + view.w * 0.55)}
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
  {#if menu}
    <PressMenu what={menu.what} x={menu.x} y={menu.y} bounds={{ w: width, h: height }} onclose={() => (menu = null)} />
  {/if}
</div>
