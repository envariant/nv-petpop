<script lang="ts">
  /** What is wrong with the shape as it stands, each with what puts it right: shown in the card, above the notes. */
  import { editor } from '../lib/editor.svelte';

  const NAME = { fore: 'The fore leg', hind: 'The hind leg' } as const;
  const problems = $derived(editor.built?.problems ?? []);
</script>

{#if problems.length}
  <ul class="mb-2 space-y-1.5" role="status" aria-label="Problems">
    {#each problems as p (p.leg)}
      <li class="flex items-center gap-2 rounded border border-dog-ear/40 bg-dog-ear/5 px-2.5 py-1.5 text-xs">
        <span class="min-w-0 flex-1 text-ink">{NAME[p.leg]} is {(p.short * editor.k).toFixed(1)} cm short of the ground.</span>
        <button class="btn flex-none px-2 py-0.5 text-xs" title="Stretch or shrink its two upper sections together so the foot just reaches the ground"
          onclick={() => editor.fitLeg(p.leg)}>Fit to the ground</button>
      </li>
    {/each}
  </ul>
{/if}
