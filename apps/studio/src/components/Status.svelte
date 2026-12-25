<script lang="ts">
  import { cx } from '@petpop/ui-svelte';
  let { status }: { status: string } = $props();
  const STYLE: Record<string, string> = {
    draft: 'bg-line text-ink', accepted: 'bg-accent text-white', rejected: 'bg-accent2 text-white', published: 'bg-ink text-white', superseded: 'bg-line text-muted',
  };
</script>

<span class={cx('shrink-0 rounded-full px-3 py-0.5 font-display text-sm md:text-base', STYLE[status] ?? 'bg-line')}>{status}</span>
