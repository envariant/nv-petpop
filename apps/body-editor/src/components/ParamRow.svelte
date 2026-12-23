<script lang="ts">
  import type { Group, Param } from '@petpop/body-shape';
  import { editor } from '../lib/editor.svelte';
  import { fmt } from '../lib/canon';

  let { spec }: { spec: Param } = $props();
  const [g, k, label, lo, hi, step, unit] = $derived(spec);
  const SUFFIX = { deg: ', °', x: ', ×', H: ', H', '': '' } as const;

  const value = $derived((editor.shape![g as Group] as Record<string, number>)[k]);
  const start = $derived((editor.start(editor.cur!)[g as Group] as Record<string, number>)[k]);
  const changed = $derived(Math.abs(value - start) > 1e-6);
  const id = $derived(`p-${g}-${k}`);
</script>

<div class="grid grid-cols-[1fr_64px] items-center gap-x-2 gap-y-0.5 py-1 pl-[34px] pr-4" data-key="{g}.{k}">
  <label class="flex items-baseline gap-1.5 text-[13px]" for={id}>
    <span>{label}{SUFFIX[unit]}</span>
    {#if changed}
      <button
        type="button"
        class="h-[7px] w-[7px] flex-none self-center rounded-full bg-dog-head"
        title="Back to the starting value ({fmt(start, step)})"
        aria-label="Back to the starting value"
        onclick={() => editor.reset(g, k)}
      ></button>
    {/if}
    {#if unit === 'H'}<span class="ml-auto text-xs text-faint">{(value * editor.breed!.height_cm).toFixed(1)} cm</span>{/if}
  </label>
  <input
    {id}
    class="w-16 rounded border border-line px-1 py-0.5 text-right text-xs"
    type="number"
    min={lo}
    max={hi}
    {step}
    value={fmt(value, step)}
    onchange={(e) => editor.set(g, k, +e.currentTarget.value)}
  />
  <input
    class="col-span-2 m-0 w-full"
    type="range"
    aria-label={label}
    min={lo}
    max={hi}
    {step}
    {value}
    oninput={(e) => editor.set(g, k, +e.currentTarget.value)}
  />
</div>
