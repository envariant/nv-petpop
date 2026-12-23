<script lang="ts">
  /** What pressing and holding a part offers: the tail's shapes, drawn; a leg's "Fit to the ground". */
  import * as BS from '@petpop/body-shape';
  import type { Shape, TailKind } from '@petpop/body-shape';
  import { editor } from '../lib/editor.svelte';
  import { tailPictures } from '../lib/tails';

  let { what, x, y, bounds, onclose }: {
    what: 'tail' | 'fore' | 'hind'; x: number; y: number; bounds: { w: number; h: number }; onclose: () => void;
  } = $props();

  const W = $derived(what === 'tail' ? 336 : 220);
  const left = $derived(Math.max(8, Math.min(x + 12, bounds.w - W - 8)));
  const top = $derived(Math.max(8, Math.min(y + 12, bounds.h - (what === 'tail' ? 200 : 110))));

  /** each tail kind on this dog, as a small picture */
  const tails = $derived(what === 'tail' && editor.shape ? tailPictures($state.snapshot(editor.shape) as Shape, 72, 48) : []);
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
      {short ? `Now ${(short.short * editor.k).toFixed(1)} cm short of the ground.` : 'Stretches or shrinks the two upper sections together so the foot just reaches the ground.'}
    </div>
  {/if}
</div>
