<script lang="ts">
  /** A parameter set on the drawing: its value, no slider. Hovering it lights up the handle that sets it. */
  import * as BS from '@petpop/body-shape';
  import type { Group, Param } from '@petpop/body-shape';
  import { editor, HANDLE_OF } from '../lib/editor.svelte';
  import { fmt } from '../lib/canon';

  let { spec }: { spec: Param } = $props();
  const [g, k, label, , , step, unit] = $derived(spec);
  const SUFFIX = { deg: '°', x: '×', H: ' H', '': '' } as const;

  const value = $derived((editor.shape![g as Group] as Record<string, number>)[k]);
  const start = $derived((editor.start(editor.cur!)[g as Group] as Record<string, number>)[k]);
  const changed = $derived(Math.abs(value - start) > 1e-6);
  const handle = $derived(HANDLE_OF[`${g}.${k}`]);
  const axis = $derived(!!BS.HANDLES.find((h) => h.id === handle)?.axis);
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div
  class="flex items-baseline gap-1.5 py-[3px] pl-[34px] pr-4 text-[13px] {editor.hot === handle ? 'bg-wash' : ''}"
  data-key="{g}.{k}"
  onpointerenter={() => (editor.hot = handle)}
  onpointerleave={() => editor.hot === handle && (editor.hot = null)}
>
  {#if axis}
    <span class="w-1.5 flex-none self-center text-center text-[10px] leading-none {editor.hot === handle ? 'font-bold text-pick' : 'text-pick'}">↔</span>
  {:else}
    <span class="h-1.5 w-1.5 flex-none self-center rounded-full border border-pick {editor.hot === handle ? 'bg-pick' : ''}"></span>
  {/if}
  <span class="min-w-0 truncate" title={label}>{label}</span>
  {#if changed}
    <button
      type="button"
      class="h-[7px] w-[7px] flex-none self-center rounded-full bg-dog-head"
      title="Back to the starting value ({fmt(start, step)})"
      aria-label="Back to the starting value"
      onclick={() => editor.reset(g, k)}
    ></button>
  {/if}
  {#if unit === 'H'}<span class="ml-auto whitespace-nowrap text-xs text-faint">{(value * editor.breed!.height_cm).toFixed(1)} cm</span>{/if}
  <span class="w-14 flex-none whitespace-nowrap text-right tabular-nums text-muted {unit === 'H' ? '' : 'ml-auto'}">{fmt(value, step)}{SUFFIX[unit]}</span>
</div>
