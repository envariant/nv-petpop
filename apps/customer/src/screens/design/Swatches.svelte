<script lang="ts">
  import { label } from '@petpop/core';
  import { PRow, Swatch } from '@petpop/ui-svelte';
  let { value, options, testId, size = '2.75rem', perRow, onpick }:
    { value: string; options: { name: string; hex: string }[]; testId: string; size?: string; perRow?: number; onpick?: (hex: string) => void } = $props();
</script>

<!-- in rows of perRow (the fur palette's rows of eight); a phone, too narrow for eight touch targets,
     halves each row, so a family still starts its own line -->
{#if perRow}
  <div class="rows grid w-full gap-2 pb-1" style:--per-row={perRow} style:--half-row={Math.ceil(perRow / 2)} style:--swatch={size}>
    {#each options as o (o.name)}
      <Swatch hex={o.hex} label={label(o.name)} {size} fit selected={o.hex.toUpperCase() === value.toUpperCase()}
        testId="{testId}-{o.name}" onclick={() => onpick?.(o.hex.toUpperCase())} />
    {/each}
  </div>
{:else}
  <PRow>
    {#each options as o (o.name)}
      <Swatch hex={o.hex} label={label(o.name)} {size} selected={o.hex.toUpperCase() === value.toUpperCase()}
        testId="{testId}-{o.name}" onclick={() => onpick?.(o.hex.toUpperCase())} />
    {/each}
  </PRow>
{/if}

<style>
  .rows { grid-template-columns: repeat(var(--per-row), minmax(0, var(--swatch))); }
  @media (max-width: 479px) { .rows { grid-template-columns: repeat(var(--half-row), minmax(0, var(--swatch))); } }
</style>
