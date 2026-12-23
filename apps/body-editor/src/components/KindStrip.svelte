<script lang="ts">
  /** The tail's kinds as a strip of pictures above the tail slider, on its own background: dragging the slider moves
   *  along it (the picture over the finger is the kind), letting go keeps it; a tap leaves it open to tap a kind. */
  import type { Shape, TailKind } from '@petpop/body-shape';
  import { untrack } from 'svelte';
  import { editor } from '../lib/editor.svelte';
  import { CELL, tailPictures } from '../lib/tails';
  let { x, y, bounds, open, onclose, el = $bindable() }: {
    /** the slider's middle, in the stage's pixels */
    x: number; y: number; bounds: { w: number; h: number };
    /** tapped, not dragged: the kinds are buttons until one is picked or the strip is closed */
    open: boolean; onclose: () => void; el?: HTMLDivElement;
  } = $props();

  const PAD = 6, H = 62;
  const tails = $derived(editor.shape ? tailPictures($state.snapshot(editor.shape) as Shape, CELL - 8, 34) : []);
  const now = $derived(editor.shape?.tail.kind);
  // the kind as it opens over the slider, unless that runs off the stage; it then stays put under the finger
  const i0 = untrack(() => Math.max(0, tails.findIndex((t) => t.kind === now)));
  const W = $derived(tails.length * CELL + 2 * PAD);
  const left = $derived(Math.max(8, Math.min(x - PAD - (i0 + 0.5) * CELL, bounds.w - W - 8)));
  const above = $derived(y - 30 - H >= 8);
  const top = $derived(above ? y - 30 - H : y + 30);
  function pick(kind: TailKind) {
    editor.setTail(kind);
    onclose();
  }
</script>

<svelte:window onkeydown={(e) => open && e.key === 'Escape' && onclose()} />
{#if open}
  <!-- svelte-ignore a11y_no_static_element_interactions, a11y_click_events_have_key_events -->
  <div class="absolute inset-0 z-10" onpointerdown={onclose}></div>
{/if}
<div
  bind:this={el}
  class="absolute z-20 flex rounded-lg border border-line bg-paper p-1.5 shadow-[0_8px_28px_rgba(29,31,35,0.18)] {open ? '' : 'pointer-events-none'}"
  style:left="{left}px"
  style:top="{top}px"
  role="listbox"
  aria-label="Tail shape"
>
  {#each tails as t (t.kind)}
    {const on = $derived(t.kind === now)}
    <button
      class="flex flex-col items-center rounded-md pb-1 pt-1.5 text-[11px] {on ? 'bg-pick/15 text-ink font-bold' : 'text-muted hover:bg-wash'}"
      style:width="{CELL}px"
      role="option"
      aria-selected={on}
      onclick={() => pick(t.kind)}
    >
      <svg width={CELL - 8} height="34" aria-hidden="true"><path d={t.d} class={on ? 'fill-pick' : 'fill-dog-body'} /></svg>
      {t.kind}
    </button>
  {/each}
  <!-- the pointer from the strip down to the slider -->
  <div class="absolute h-3 w-3 rotate-45 border-line bg-paper {above ? '-bottom-1.5 border-b border-r' : '-top-1.5 border-l border-t'}"
    style:left="{Math.max(10, Math.min(x - left - 6, W - 22))}px"></div>
</div>
