<script lang="ts">
  import { cx } from '@petpop/ui-svelte';
  let { status }: { status: string } = $props();
  const STYLE: Record<string, string> = {
    draft: 'bg-line text-ink', accepted: 'bg-success text-on-status', rejected: 'bg-danger text-on-status', published: 'bg-ink text-white', superseded: 'bg-line text-muted',
    done: 'bg-success text-on-status', failed: 'bg-danger text-on-status',
  };
</script>

<span class={cx('shrink-0 rounded-full px-3 py-0.5 font-display text-sm md:text-base', STYLE[status] ?? 'bg-line')}>{status}</span>
