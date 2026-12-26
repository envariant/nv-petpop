<script lang="ts">
  // Curation (BRIEF Section 16, M8): the batch spec builder (breeds x variants x seeds) and the batches so far.
  // One-off figurines (bespoke jobs) keep the Build, Brief and Name flow.
  import { untrack } from 'svelte';
  import { StudioApi } from '@petpop/core';
  import type { Breed } from '@petpop/core';
  import { Chip, PButton, PRow, PSection, PTitle } from '@petpop/ui-svelte';
  import { usePoll } from '../composables.svelte';
  import { MAX_FIGURINES, VARIANTS, useCurate } from '../stores/curate.svelte';
  import { useSession } from '../stores/session.svelte';
  import Notice from '../components/Notice.svelte';
  import Page from '../components/Page.svelte';
  import ProfilePicker from '../components/ProfilePicker.svelte';
  import SpeciesChips from '../components/SpeciesChips.svelte';
  import Status from '../components/Status.svelte';
  const c = useCurate();
  const s = useSession();
  let breeds = $state<Breed[]>([]);
  $effect.pre(() => {
    const sp = c.species;
    untrack(() => void StudioApi.breeds(sp).then((r) => (breeds = r.items)).catch(() => (breeds = [])));
  });
  usePoll(() => c.loadBatches(), 3000);
  const total = $derived(c.breeds.length * c.variants.length * c.seeds);
  function open(id: string) {
    void c.openBatch(id);
    s.go('review');
  }
</script>

<Page testId="generate" wide>
  <div class="grid gap-8 xl:grid-cols-[minmax(0,1fr)_28rem]">
    <div>
      <PTitle sub="Breeds x variants x seeds, each a full pipeline run; every figurine becomes a family on its own mesh, checked.">New batch</PTitle>
      <Notice error={c.error} notice={c.notice} />
      <PSection title="Species"><SpeciesChips /></PSection>
      <PSection title="Breeds ({c.breeds.length})" testId="batch-breeds">
        <PRow>{#each breeds as b (b.id)}<Chip selected={c.breeds.includes(b.id)} testId="batch-breed-{b.id}" onclick={() => c.toggleBreed(b.id)}>{b.label}</Chip>{/each}</PRow>
      </PSection>
      <PSection title="Variants" testId="batch-variants">
        <PRow>{#each VARIANTS as v (v.label)}<Chip selected={c.variants.includes(v.label)} testId="batch-variant-{v.label}" onclick={() => c.toggleVariant(v.label)}>{v.title}</Chip>{/each}</PRow>
      </PSection>
      <PSection title="Seeds per variant">
        <div class="flex items-center gap-4">
          <PButton variant="soft" testId="seeds-minus" onclick={() => (c.seeds = Math.max(1, c.seeds - 1))}>−</PButton>
          <span class="w-12 text-center font-display text-3xl" data-testid="seeds">{c.seeds}</span>
          <PButton variant="soft" testId="seeds-plus" onclick={() => (c.seeds = Math.min(10, c.seeds + 1))}>+</PButton>
        </div>
      </PSection>
      <ProfilePicker />
      <div class="flex flex-wrap items-center gap-4">
        <PButton class="flex-1" disabled={!total || total > MAX_FIGURINES || c.busy} testId="start-batch" onclick={() => c.startBatch()}>
          {total > MAX_FIGURINES ? `${total} figurines: at most ${MAX_FIGURINES}` : `Generate ${total} figurine${total === 1 ? '' : 's'}`}
        </PButton>
        <PButton variant="ghost" testId="one-off" onclick={() => s.clearFigure('species')}>One-off figurine ›</PButton>
      </div>
    </div>
    <PSection title="Batches" testId="batch-list">
      {#if c.batches.length === 0}<p class="text-base text-muted">No batches yet.</p>{/if}
      {#each c.batches as b (b.batch_id)}
        <button data-testid="batch-{b.batch_id}"
          class="hit mb-2 flex w-full items-center justify-between gap-3 rounded-tile bg-card p-4 text-left text-base shadow-soft" onclick={() => open(b.batch_id)}>
          <span>
            <b>{b.species}</b> · {b.summary.finished}/{b.summary.figurines} done · {b.summary.passed_qc}/{b.summary.candidates} pass QC ·
            {b.summary.meshes_published} meshes published · by {b.created_by}{#if b.genai_profile}{' '}<span data-testid="batch-profile-{b.batch_id}">
              · on {b.genai_profile}{b.pipeline ? `, ${b.pipeline.replace('_', ' ')}` : ''}</span>{/if}
          </span>
          <Status status={b.status} />
        </button>
      {/each}
    </PSection>
  </div>
</Page>
