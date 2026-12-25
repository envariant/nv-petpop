<script lang="ts">
  import type { Snippet } from 'svelte';
  let { sub, children }: { sub?: string; children?: Snippet } = $props();
</script>

<header class="mb-4 md:mb-6">
  <h1 class="font-display text-3xl font-semibold leading-tight md:text-4xl">{@render children?.()}</h1>
  {#if sub}<p class="mt-1 text-base text-muted md:text-lg">{sub}</p>{/if}
</header>
