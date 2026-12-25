<script lang="ts">
  import type { Snippet } from 'svelte';
  import { cx } from './mode';
  // `lines` fixes the name to that many lines (clamped) under a picture box of fixed height, so every tile of a grid
  // has its picture and its name at the same place whatever the name's length; `fullLabel` is what a screen reader
  // hears and a pointer's tooltip shows when the shown label is a short form of it.
  let { label, fullLabel, lines, selected, highlight, testId, dashed, onclick, children }:
    { label: string; fullLabel?: string; lines?: number; selected?: boolean; highlight?: boolean; testId?: string; dashed?: boolean; onclick?: () => void; children?: Snippet } = $props();
  // the line height is set here, not by the text size's class (md:text-lg brings its own), so the box is lines high
  const nameStyle = $derived(lines
    ? `display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: ${lines}; overflow: hidden; line-height: 1.25; height: ${lines * 1.25}em; flex-shrink: 0; overflow-wrap: anywhere`
    : undefined);
</script>

<button
  aria-pressed={selected}
  aria-label={fullLabel ?? label}
  title={fullLabel && fullLabel !== label ? fullLabel : undefined}
  data-testid={testId}
  class={cx(
    'press hit flex min-h-[6rem] flex-col items-center gap-1 rounded-tile border-4 bg-card p-2 shadow-soft transition-colors',
    lines ? 'justify-start' : 'justify-center',
    selected ? 'border-accent' : dashed ? 'border-dashed border-line' : 'border-transparent',
    highlight && 'ring-highlight',
  )}
  onclick={() => onclick?.()}
>
  {@render children?.()}
  <span class={cx('font-display text-base font-medium leading-tight md:text-lg', !!lines && 'w-full text-center')} style={nameStyle}
    data-testid={testId && lines ? `${testId}-name` : undefined}>{label}</span>
</button>
