<script lang="ts">
  import { PALETTE, PALETTE_ORDER, label, nearestPalette } from '@petpop/core';
  import { Chip, Swatch, cx } from '@petpop/ui-svelte';
  import { useSession } from '../../stores/session.svelte';
  import { useHighlight, useValue } from './vocab';
  import ColourWheel from './ColourWheel.svelte';
  let { path, optional }: { path: 'colour.base' | 'colour.secondary'; optional?: boolean } = $props();
  const s = useSession();
  const hl = useHighlight();
  const value = useValue();
  let wheel = $state(false);
  const current = $derived(value(path) as { name: string; hex: string } | undefined);
  const isCustom = $derived(!!current && !PALETTE_ORDER.some((n) => PALETTE[n].hex.toUpperCase() === current!.hex.toUpperCase()));
</script>

<div>
  <div class="flex flex-wrap gap-2">
    {#if optional}
      <button data-testid="swatch-{path}-none" aria-pressed={!current}
        class={cx('hit h-12 w-12 rounded-full border-4 border-dashed font-display text-xs', !current ? 'border-accent' : 'border-line')} onclick={() => s.tap(path, undefined)}>None</button>
    {/if}
    {#each PALETTE_ORDER as n (n)}
      <Swatch hex={PALETTE[n].hex} label={label(n)} testId="swatch-{path}-{n}"
        selected={current?.hex.toUpperCase() === PALETTE[n].hex.toUpperCase()} highlight={current?.name === n && hl(path)} onclick={() => s.tap(path, { name: n, hex: PALETTE[n].hex })} />
    {/each}
    <button data-testid="swatch-{path}-custom" aria-label="Custom colour" aria-pressed={isCustom}
      class={cx('hit h-12 w-12 rounded-full border-4 shadow-soft', isCustom ? 'border-accent' : 'border-card')}
      style:background={isCustom ? current!.hex : 'conic-gradient(red, yellow, lime, cyan, blue, magenta, red)'} onclick={() => (wheel = !wheel)}></button>
  </div>
  {#if wheel}
    <div class="mt-4 flex items-center gap-6">
      <ColourWheel onpick={(hex) => s.tap(path, { name: nearestPalette(hex), hex })} />
      <Chip onclick={() => (wheel = false)}>Done</Chip>
    </div>
  {/if}
</div>
