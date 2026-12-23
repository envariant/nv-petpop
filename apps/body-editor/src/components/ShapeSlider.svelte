<script lang="ts">
  /** Wedge to oblong as a card above its handle, on its own background: this dog's trunk at each end and a plain slider
   *  between them. Dragging the handle moves along the slider (the value under the finger); a tap leaves the card open
   *  to use the slider. */
  import type { Shape } from '@petpop/body-shape';
  import * as BS from '@petpop/body-shape';
  import { untrack } from 'svelte';
  import { editor } from '../lib/editor.svelte';
  import { fitPath } from '../lib/tails';

  const TRACK = 220;
  let { x, y, bounds, open, onclose, track = $bindable() }: {
    /** the handle's middle, in the stage's pixels */
    x: number; y: number; bounds: { w: number; h: number };
    open: boolean; onclose: () => void;
    /** the slider's track, for the handle's drag to read the value under the finger */
    track?: HTMLInputElement;
  } = $props();

  const PIC = 64, GAP = 10, PAD = 10, H = 84;
  /** the trunk at each end, this dog otherwise as it is */
  const ends = $derived.by(() => {
    if (!editor.shape) return [];
    const s = $state.snapshot(editor.shape) as Shape;
    return [0, 1].map((v) => fitPath(BS.build({ ...s, trunk: { ...s.trunk, inflate: v } }, null).regions.trunk[0], PIC, 40));
  });
  const v = $derived(editor.shape?.trunk.inflate ?? 0);
  const W = PAD + PIC + GAP + TRACK + GAP + PIC + PAD;
  // the value's place on the track over the handle as it opens, unless that runs off the stage; it then stays put,
  // so the track stays under the finger
  const v0 = untrack(() => v);
  const left = $derived(Math.max(8, Math.min(x - (PAD + PIC + GAP + v0 * TRACK), bounds.w - W - 8)));
  const above = $derived(y - 30 - H >= 8);
  const top = $derived(above ? y - 30 - H : y + 30);
</script>

<svelte:window onkeydown={(e) => open && e.key === 'Escape' && onclose()} />
{#if open}
  <!-- svelte-ignore a11y_no_static_element_interactions, a11y_click_events_have_key_events -->
  <div class="absolute inset-0 z-10" onpointerdown={onclose}></div>
{/if}
<div
  class="absolute z-20 rounded-lg border border-line bg-paper shadow-[0_8px_28px_rgba(29,31,35,0.18)] {open ? '' : 'pointer-events-none'}"
  style:left="{left}px"
  style:top="{top}px"
  style:width="{W}px"
  style:height="{H}px"
  role="group"
  aria-label="Wedge to oblong"
>
  <div class="flex items-center" style:padding="0 {PAD}px" style:gap="{GAP}px" style:height="{H - 22}px">
    <svg width={PIC} height="40" aria-hidden="true"><path d={ends[0]} class={v < 0.5 ? 'fill-pick' : 'fill-dog-body'} /></svg>
    <input
      bind:this={track}
      type="range"
      min="0"
      max="1"
      step="0.01"
      value={v}
      aria-label="Wedge to oblong"
      class="accent-pick"
      style:width="{TRACK}px"
      oninput={(e) => editor.set('trunk', 'inflate', +e.currentTarget.value)}
    />
    <svg width={PIC} height="40" aria-hidden="true"><path d={ends[1]} class={v >= 0.5 ? 'fill-pick' : 'fill-dog-body'} /></svg>
  </div>
  <div class="flex justify-between text-[11px] text-muted" style:padding="0 {PAD}px">
    <span style:width="{PIC}px" class="text-center">wedge</span>
    <span class="font-bold text-ink">{v.toFixed(2)}</span>
    <span style:width="{PIC}px" class="text-center">oblong</span>
  </div>
  <div class="absolute h-3 w-3 rotate-45 border-line bg-paper {above ? '-bottom-1.5 border-b border-r' : '-top-1.5 border-l border-t'}"
    style:left="{Math.max(10, Math.min(x - left - 6, W - 22))}px"></div>
</div>
