<script lang="ts">
  let { error, notice, prefix }: { error?: string | null; notice?: string | null; prefix?: string } = $props();
</script>

{#if error || notice}
  <p class={['mb-4 text-base font-semibold md:text-lg', error ? 'text-accent2' : 'text-accent']}
    data-testid="{prefix ?? 'curate'}-{error ? 'error' : 'notice'}">{error ?? notice}</p>
{/if}
