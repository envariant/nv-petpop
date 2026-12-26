<script lang="ts">
  import type { Snippet } from 'svelte';
  import { cx } from './mode';
  let { selected, highlight, testId, onclick, children }: { selected?: boolean; highlight?: boolean; testId?: string; onclick?: () => void; children?: Snippet } = $props();
</script>

<button
  aria-pressed={selected}
  data-testid={testId}
  class={cx('press hit shrink-0 rounded-full border-4 px-4 py-1.5 font-display text-base md:text-lg', selected ? 'border-accent bg-accent text-on-accent' : 'border-line bg-card text-ink', highlight && 'ring-highlight')}
  onclick={() => onclick?.()}
>
  {@render children?.()}
</button>
