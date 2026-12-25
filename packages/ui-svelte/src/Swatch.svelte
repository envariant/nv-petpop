<script lang="ts">
  import { cx } from './mode';
  let { hex, label, selected, highlight, testId, size = '3rem', fit, onclick }:
    { hex: string; label: string; selected?: boolean; highlight?: boolean; testId?: string; size?: string; fit?: boolean; onclick?: () => void } = $props();
  const style = $derived(fit ? `width: 100%; max-width: ${size}; aspect-ratio: 1; background: ${hex}` : `width: ${size}; height: ${size}; background: ${hex}`);
</script>

<button
  aria-label={label}
  aria-pressed={selected}
  data-testid={testId}
  class={cx('press hit shrink-0 rounded-full border-4 shadow-soft', selected ? 'border-accent' : 'border-card', highlight && 'ring-highlight')}
  {style}
  onclick={() => onclick?.()}
></button>
