<script lang="ts">
  /** The dog to scale in cm on a 10 cm grid, as the contact sheets draw it, with handles to drag. */
  import * as BS from '@petpop/body-shape';
  import type { Part, Point, Shape } from '@petpop/body-shape';
  import { editor } from '../lib/editor.svelte';

  const FILL: Record<Part, string> = {
    far: 'fill-dog-far', body: 'fill-dog-body', head: 'fill-dog-head', ear: 'fill-dog-ear', dark: 'fill-dog-dark',
  };
  type Box = { x: number; w: number; top: number; bottom: number };

  let svg: SVGSVGElement | undefined = $state();
  let width = $state(800);
  let dragging = $state<string | null>(null);

  const path = (pts: Point[], k: number) => 'M' + pts.map(([x, y]) => `${(x * k).toFixed(2)},${(y * k).toFixed(2)}`).join('L') + 'Z';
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
      id, k: editor.byId[id].height_cm, parts: BS.build(ghostShape(id), editor.byId[id].ctx).parts,
    }));
  });
  const startParts = $derived(editor.cur && editor.breed ? BS.build(editor.start(editor.cur), editor.breed.ctx).parts : []);

  // The frame grows to keep the dog in view but does not shrink while you drag; it is set afresh on another breed.
  let box: Box | null = null;
  let boxKey = '';
  const view = $derived.by((): Box | null => {
    const b = editor.breed, built = editor.built;
    if (!b || !built) return null;
    const k = b.height_cm;
    const key = `${editor.cur}|${editor.show.ghosts}|${editor.reframe}`;
    const [x0, x1, y1] = extent(built.parts, k);
    if (!box || key !== boxKey || x0 < box.x || x1 > box.x + box.w || y1 > box.top) {
      let [a, c, t] = extent([...built.parts, ...startParts], k);
      for (const g of ghosts) {
        const e = extent(g.parts, g.k);
        a = Math.min(a, e[0]);
        c = Math.max(c, e[1]);
        t = Math.max(t, e[2]);
      }
      const m = Math.max(c - a, t) * 0.12;
      box = { x: a - m, w: c - a + 2 * m, top: t + m, bottom: -m * 0.6 };
      boxKey = key;
    }
    return box;
  });
  const px = $derived(view ? view.w / Math.max(width, 1) : 1);
  const rows = $derived(view ? Array.from({ length: Math.max(0, Math.ceil(view.top / 10) - 1) }, (_, i) => (i + 1) * 10) : []);
  const cols = $derived.by(() => {
    if (!view) return [];
    const out = [];
    for (let x = Math.ceil(view.x / 10) * 10; x < view.x + view.w; x += 10) out.push(x);
    return out;
  });
  const hs = $derived(editor.built && editor.show.joints ? BS.handles(editor.built) : []);
  const problems = $derived(
    (editor.built?.problems ?? [])
      .map((p) => p.text.replace(/([0-9.]+) H/, (_, v) => `${(+v * (editor.breed?.height_cm ?? 1)).toFixed(1)} cm`))
      .join(' · '),
  );

  function pointer(e: PointerEvent): [number, number] {
    const pt = svg!.createSVGPoint();
    pt.x = e.clientX;
    pt.y = e.clientY;
    const q = pt.matrixTransform(svg!.getScreenCTM()!.inverse());
    const k = editor.breed!.height_cm;
    return [q.x / k, -q.y / k];
  }
  function grab(e: PointerEvent, name: string) {
    dragging = name;
    svg?.setPointerCapture(e.pointerId);
    e.preventDefault();
  }
  const move = (e: PointerEvent) => dragging && editor.drag(dragging, pointer(e));
  const drop = () => {
    dragging = null;
    editor.hot = null;
  };
</script>

{#snippet handle(p: Point, name: string, label: string, k: number)}
  {const on = $derived(dragging === name || editor.hot === name)}
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <circle
    data-handle={name}
    cx={p[0] * k}
    cy={p[1] * k}
    r={px * (on ? 7.5 : 5.5)}
    stroke-width={px * 2}
    class="cursor-grab stroke-pick {on ? 'fill-pick' : 'fill-paper'}"
    onpointerdown={(e) => grab(e, name)}
    onpointerenter={() => (editor.hot = name)}
    onpointerleave={() => editor.hot === name && !dragging && (editor.hot = null)}
  ><title>{label}</title></circle>
{/snippet}

<div class="relative min-h-0 flex-1 border-y border-line" bind:clientWidth={width}>
  {#if view && editor.breed && editor.built}
    {const k = $derived(editor.breed.height_cm)}
    {const built = $derived(editor.built)}
    <svg
      bind:this={svg}
      class="block h-full w-full touch-none select-none"
      viewBox="{view.x} {-view.top} {view.w} {view.top - view.bottom}"
      preserveAspectRatio="xMidYMid meet"
      onpointermove={move}
      onpointerup={drop}
      onpointercancel={drop}
      role="img"
      aria-label="{editor.breed.label} from the side"
    >
      <g transform="scale(1,-1)">
        {#each rows as y (y)}
          <line x1={view.x} x2={view.x + view.w} y1={y} y2={y} stroke-width={px} class={y % 50 ? 'stroke-grid' : 'stroke-line'} />
          {#if y % 50 === 0}
            <text x={view.x + 6 * px} y={-y - 4 * px} font-size={11 * px} class="fill-faint" transform="scale(1,-1)">{y} cm</text>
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
            {#if part !== 'far'}<path d={path(p, k)} class="fill-dog-start" />{/if}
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
          {#each hs as h (h.id)}{@render handle(h.point, h.id, h.label, k)}{/each}
        {/if}
      </g>
    </svg>
  {/if}
</div>
<div class="min-h-[34px] px-5 py-2 text-dog-ear" role="status">{problems}</div>
