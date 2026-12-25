<script lang="ts">
  import type { Snippet } from 'svelte';
  import { PButton } from '@petpop/ui-svelte';
  let { back, next, nextLabel = 'Next', nextDisabled, children }:
    { back?: () => void; next?: () => void; nextLabel?: string; nextDisabled?: boolean; children?: Snippet } = $props();
</script>

<nav class="flex shrink-0 items-center justify-between gap-4 border-t-2 border-line bg-paper px-4 py-3 md:px-8 md:py-4">
  {#if back}<PButton variant="soft" testId="nav-back" onclick={() => back()}>‹ Back</PButton>{:else}<span></span>{/if}
  {@render children?.()}
  {#if next}<PButton disabled={nextDisabled} testId="nav-next" onclick={() => next()}>{nextLabel} ›</PButton>{/if}
</nav>
