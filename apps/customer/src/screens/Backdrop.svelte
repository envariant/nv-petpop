<script lang="ts">
  // An overlay's backdrop (still there, offline, the staff panel): it fades in.
  import type { Snippet } from 'svelte';
  import { fadeIn } from '@petpop/ui-svelte';
  let { testId, children }: { testId: string; children?: Snippet } = $props();
</script>

<div in:fadeIn|global data-testid={testId} class="absolute inset-0 z-40 flex items-center justify-center bg-ink/60 p-4 md:p-10">
  <div class="max-h-full w-full max-w-2xl overflow-y-auto rounded-tile bg-paper p-6 shadow-soft md:p-10">{@render children?.()}</div>
</div>
