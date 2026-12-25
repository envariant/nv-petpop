<script lang="ts">
  // The dimmed layer under an overlay (Offline, the queue panel): it fades in.
  import type { Snippet } from 'svelte';
  import { fadeIn } from '@petpop/ui-svelte';
  let { testId, children }: { testId: string; children?: Snippet } = $props();
</script>

<div data-testid={testId} class="absolute inset-0 z-40 flex items-center justify-center bg-ink/60 p-4 md:p-12" in:fadeIn|global>{@render children?.()}</div>
