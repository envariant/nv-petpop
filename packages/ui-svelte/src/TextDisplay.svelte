<script lang="ts">
  let { value, placeholder, testId }: { value: string; placeholder: string; testId?: string } = $props();
</script>

<div data-testid={testId} class="rounded-tile border-4 border-line bg-card px-4 py-3 text-xl md:text-2xl">
  {#if value}<span>{value}</span>{:else}<span class="text-muted">{placeholder}</span>{/if}
  <span class="ml-1 inline-block h-[1em] w-0.5 animate-pulse bg-accent align-middle"></span>
</div>
