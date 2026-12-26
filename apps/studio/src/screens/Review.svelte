<script lang="ts">
  // Curation: the review grid. Each figurine is one candidate, a family on its own mesh, with its turntable and mesh
  // QC; accept, reject, star heroes and publish.
  import { onMount } from 'svelte';
  import { PButton, PTitle } from '@petpop/ui-svelte';
  import { usePoll, when } from '../composables.svelte';
  import { useCurate } from '../stores/curate.svelte';
  import { useSession } from '../stores/session.svelte';
  import Notice from '../components/Notice.svelte';
  import Page from '../components/Page.svelte';
  import FigurineCard from './review/FigurineCard.svelte';
  const c = useCurate();
  const s = useSession();
  onMount(async () => {
    await c.loadBatches();
    if (!c.batch && c.batches[0]) await c.openBatch(c.batches[0].batch_id);
  });
  usePoll(() => c.refreshBatch(), 2000);
  // the list, with the open batch as it is now (the list is loaded once; the open batch is polled)
  const batches = $derived.by(() => {
    const now = c.batch;
    if (!now || !c.batches.some((b) => b.batch_id === now.batch_id)) return now ? [now, ...c.batches] : c.batches;
    return c.batches.map((b) => (b.batch_id === now.batch_id ? now : b));
  });
  const all = $derived(c.batch ? c.batch.figurines.flatMap((f) => f.candidates) : []);
  const passing = $derived(all.filter((x) => !x.auto_rejected && x.status === 'draft'));
  const accepted = $derived(all.filter((x) => x.status === 'accepted'));
  async function publishAll() {
    const sp = c.batch!.species;
    for (const x of accepted) await c.publish({ species: sp, kind: x.kind, id: x.id });
    await c.refreshBatch();
  }
  const summary = $derived.by(() => {
    if (!c.batch) return '';
    const m = c.batch.summary;
    return `${m.finished}/${m.figurines} figurines done · ${m.passed_qc}/${m.candidates} pass QC · ${m.accepted} accepted · ${m.published} published · ${m.meshes_published} meshes`;
  });
</script>

{#if !c.batch}
  <div class="flex h-full flex-col items-center justify-center gap-6 px-4 text-center" data-testid="review">
    <PTitle sub="Start a batch in Generate.">Nothing to review</PTitle>
    <PButton onclick={() => s.go('generate')}>New batch</PButton>
  </div>
{:else}
  <Page testId="review" wide>
    <div class="flex flex-wrap items-start justify-between gap-x-6">
      <PTitle sub={summary}>Review {c.batch.species} batch</PTitle>
      <label class="mb-4 flex items-center gap-2 text-base">
        <span class="text-muted">Batch</span>
        <select value={c.batch.batch_id} data-testid="review-batch" class="hit max-w-[22rem] rounded-xl border-2 border-line bg-card px-3 py-2 text-ink" onchange={(e) => c.openBatch(e.currentTarget.value)}>
          {#each batches as b (b.batch_id)}<option value={b.batch_id}>{when(b.created_at)} · {b.species} · {b.summary.finished}/{b.summary.figurines} done · {b.created_by}</option>{/each}
        </select>
      </label>
    </div>
    <Notice error={c.error} notice={c.notice} />
    <div class="mb-4 flex flex-wrap gap-3">
      <PButton variant="soft" disabled={!passing.length || c.busy} testId="accept-passing" onclick={() => c.decide(passing.map((x) => ({ item_id: x.id, action: 'accept' as const })))}>
        Accept {passing.length} that passed QC
      </PButton>
      <PButton disabled={!accepted.length || c.busy} testId="publish-accepted" onclick={publishAll}>Publish {accepted.length} accepted</PButton>
    </div>
    <p class="mb-4 text-sm text-muted md:text-base">Fix in Blender: download a figurine's GLB from the queue, edit it, and re-run it as a one-off; it comes back here as a mesh of its own for review.</p>
    <div class="grid gap-4 2xl:grid-cols-2">
      {#each c.batch.figurines as f (f.job_id)}<FigurineCard {f} />{/each}
    </div>
  </Page>
{/if}
