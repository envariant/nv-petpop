<script lang="ts">
  import type { Snippet } from 'svelte';
  // `class` is added after the section's own (layout from the parent)
  let { title, testId, children, class: className }: { title: string; testId?: string; children?: Snippet; class?: string } = $props();
</script>

<section class={['mb-6', className]} data-testid={testId}>
  <h3 class="mb-2 font-display text-lg font-semibold md:text-xl">{title}</h3>
  {@render children?.()}
</section>
