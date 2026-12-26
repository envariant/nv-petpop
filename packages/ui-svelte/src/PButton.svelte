<script lang="ts">
  import type { Snippet } from 'svelte';
  import { cx } from './mode';
  // `class` is added after the button's own classes (layout from the parent: flex-1, my-4, ...)
  let { variant = 'primary', disabled, testId, onclick, children, class: className }:
    { variant?: 'primary' | 'ghost' | 'soft'; disabled?: boolean; testId?: string; onclick?: () => void; children?: Snippet; class?: string } = $props();
</script>

<button
  {disabled}
  data-testid={testId}
  class={cx(
    'press hit whitespace-nowrap rounded-tile px-4 py-2.5 font-display text-lg font-semibold transition-colors disabled:opacity-40 md:px-6 md:py-3 md:text-2xl',
    variant === 'primary' && 'bg-accent text-on-accent shadow-soft',
    variant === 'soft' && 'bg-card text-ink shadow-soft',
    variant === 'ghost' && 'bg-transparent text-muted',
    className,
  )}
  onclick={() => onclick?.()}
>
  {@render children?.()}
</button>
