<script lang="ts">
  // What is being ordered, before it is placed: the figurine as designed, its name and what it costs, line by line.
  import { FigureView, KitFigureView } from '@petpop/ui-svelte';
  import { useDesign } from '../stores/design.svelte';
  import { useSession } from '../stores/session.svelte';
  const s = useSession();
  const d = useDesign();
</script>

<div class="mb-4 flex shrink-0 items-center gap-4 rounded-tile bg-card p-3 shadow-soft" data-testid="order-summary">
  <div class="h-28 w-28 shrink-0">
    {#if d.kitMode && d.kit && d.kitComposition}
      <KitFigureView manifest={d.kitManifest()} kit={d.kit} composition={d.kitComposition} url={d.fileUrl} interactive={false} testId="summary-figure" />
    {:else if d.lib && d.composition}
      <FigureView lib={d.lib} composition={d.composition} interactive={false} testId="summary-figure" />
    {/if}
  </div>
  <div class="min-w-0 flex-1 text-base">
    <p class="truncate font-display text-xl font-semibold">{d.active?.pet_name}{#if s.breed}<span class="font-normal text-muted">{' '}· {s.breed.short_label}</span>{/if}</p>
    {#if d.quote}
      {#each d.quote.items as it, i (i)}
        <div class="flex justify-between gap-3 text-muted"><span>{it.label}</span><span>S${it.amount}</span></div>
      {/each}
      <div class="mt-1 flex justify-between gap-3 border-t-2 border-line pt-1 font-semibold"><span>Total</span><span data-testid="summary-total">S${d.quote.total.amount}</span></div>
    {/if}
  </div>
</div>
