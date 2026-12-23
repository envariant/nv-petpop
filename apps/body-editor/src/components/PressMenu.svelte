<script lang="ts">
  /** What pressing and holding a part offers: the tail's shapes, drawn; a leg's "Fit to the ground". */
  import * as BS from '@petpop/body-shape';
  import type { Point, Shape, TailKind } from '@petpop/body-shape';
  import { editor } from '../lib/editor.svelte';

  let { what, x, y, bounds, onclose }: {
    what: 'tail' | 'fore' | 'hind'; x: number; y: number; bounds: { w: number; h: number }; onclose: () => void;
  } = $props();

  const W = $derived(what === 'tail' ? 336 : 220);
  const left = $derived(Math.max(8, Math.min(x + 12, bounds.w - W - 8)));
  const top = $derived(Math.max(8, Math.min(y + 12, bounds.h - (what === 'tail' ? 200 : 110))));

  /** each tail kind on this dog, as a small picture */
  const tails = $derived.by(() => {
    if (what !== 'tail' || !editor.shape) return [];
    const base = $state.snapshot(editor.shape) as Shape;
    return BS.TAILS.map((kind) => {
      const poly = BS.build({ ...base, tail: { ...base.tail, kind } }, null).regions.tail[0];
      return { kind, d: fit(poly, 72, 48) };
    });
  });
  function fit(poly: Point[], w: number, h: number): string {
    const xs = poly.map((p) => p[0]), ys = poly.map((p) => p[1]);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const k = Math.min((w - 8) / Math.max(x1 - x0, 1e-6), (h - 8) / Math.max(y1 - y0, 1e-6));
    const ox = (w - (x1 - x0) * k) / 2, oy = (h - (y1 - y0) * k) / 2;
    return 'M' + poly.map(([a, b]) => `${(ox + (a - x0) * k).toFixed(1)},${(h - oy - (b - y0) * k).toFixed(1)}`).join('L') + 'Z';
  }
  const short = $derived(
    what === 'tail' ? null : editor.built?.problems.find((p) => p.leg === what) ?? null,
  );
  function pick(kind: TailKind) {
    editor.setTail(kind);
    onclose();
  }
  function fitLeg() {
    if (what !== 'tail') editor.fitLeg(what);
    onclose();
  }
</script>

<svelte:window onkeydown={(e) => e.key === 'Escape' && onclose()} />
<!-- svelte-ignore a11y_no_static_element_interactions, a11y_click_events_have_key_events -->
<div class="absolute inset-0 z-10" onpointerdown={onclose}></div>
<div
  class="absolute z-20 rounded border border-line bg-paper p-3 shadow-[0_6px_24px_rgba(29,31,35,0.14)]"
  style:left="{left}px"
  style:top="{top}px"
  style:width="{W}px"
  role="dialog"
  aria-label={what === 'tail' ? 'Tail shape' : `${BS.GROUPS[what]}`}
>
  {#if what === 'tail'}
    <div class="mb-2 text-xs font-bold uppercase tracking-wider text-muted">Tail shape</div>
    <div class="grid grid-cols-4 gap-1.5">
      {#each tails as t (t.kind)}
        <button
          class="flex flex-col items-center gap-0.5 rounded border px-1 pb-1 pt-1.5 text-xs hover:bg-wash {t.kind === editor.shape?.tail.kind ? 'border-ink' : 'border-line'}"
          aria-pressed={t.kind === editor.shape?.tail.kind}
          onclick={() => pick(t.kind)}
        >
          <svg width="72" height="48" viewBox="0 0 72 48" aria-hidden="true"><path d={t.d} class="fill-dog-body" /></svg>
          {t.kind}
        </button>
      {/each}
    </div>
  {:else}
    <div class="mb-2 text-xs font-bold uppercase tracking-wider text-muted">{BS.GROUPS[what]}</div>
    <button class="btn w-full font-bold" onclick={fitLeg}>Fit to the ground</button>
    <div class="mt-1.5 text-xs text-muted">
      {short ? `Now ${(short.short * (editor.breed?.height_cm ?? 1)).toFixed(1)} cm short of the ground.` : 'Stretches or shrinks the two upper sections together so the foot just reaches the ground.'}
    </div>
  {/if}
</div>
