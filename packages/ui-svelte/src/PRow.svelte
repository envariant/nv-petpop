<script lang="ts">
  import type { Snippet } from 'svelte';
  let { children }: { children?: Snippet } = $props();
</script>

<div class="no-scrollbar flex flex-wrap gap-2 pb-1">{@render children?.()}</div>
