<script lang="ts">
  // Manual mode inbox: each card is a request the pipeline would have sent the GenAI API, shown so the
  // operator can run it in the vendor's own app (Tripo Studio). The list sits beside the task on a wide screen.
  import { Chip, PRow, PSection, PTitle, cx } from '@petpop/ui-svelte';
  import { onChange, usePoll } from '../composables.svelte';
  import { useManual, type ManualFilter } from '../stores/manual.svelte';
  import Notice from '../components/Notice.svelte';
  import Page from '../components/Page.svelte';
  import Detail from './manual/Detail.svelte';
  const m = useManual();
  usePoll(() => m.load(), 5000);
  onChange(() => m.filter, () => m.load());
  const selected = $derived(m.tasks.find((t) => t.task_id === m.selectedId) ?? null);
  const FILTERS: ManualFilter[] = ['pending', 'submitted', 'all'];
</script>

<Page testId="manual" wide>
  <PTitle sub="Requests the pipeline would send the GenAI API. Run each in the vendor's app, then upload the output here.">Manual tasks ({m.pending} waiting)</PTitle>
  <Notice error={m.error} notice={m.notice} prefix="manual" />
  <PRow>{#each FILTERS as f (f)}<Chip selected={m.filter === f} testId="manual-filter-{f}" onclick={() => (m.filter = f)}>{f}</Chip>{/each}</PRow>
  <div class="mt-4 flex flex-col gap-6 lg:flex-row lg:items-start">
    <PSection title="Tasks" testId="manual-list" class="lg:w-[26rem] lg:shrink-0">
      {#if m.tasks.length === 0}<p class="text-base text-muted">Nothing waiting. Jobs on a manual profile stop here for you.</p>{/if}
      {#each m.tasks as t (t.task_id)}
        <button data-testid="manual-task-{t.task_id}"
          class={cx('hit mb-2 flex w-full items-center justify-between gap-3 rounded-tile p-4 text-left text-base shadow-soft', t.task_id === m.selectedId ? 'bg-accent text-on-accent' : 'bg-card')}
          onclick={() => m.select(t.task_id)}>
          <span><b>{t.title}</b> · {t.pet_name ?? t.breed_label ?? t.species} · job {t.job_id}</span>
          <span class={cx('shrink-0 rounded-full px-3 py-0.5 font-display text-sm', t.status === 'pending' ? 'bg-accent2 text-white' : 'bg-line text-ink')}>{t.status}</span>
        </button>
      {/each}
    </PSection>
    <div class="min-w-0 flex-1">{#if selected}<Detail t={selected} />{/if}</div>
  </div>
</Page>
