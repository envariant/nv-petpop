<script lang="ts">
  // The studio queue: what is running, what waits, the last 20 jobs with open, retry and reprint.
  import { onMount } from 'svelte';
  import { StudioApi } from '@petpop/core';
  import type { StaffJob, StaffQueue } from '@petpop/core';
  import { PButton } from '@petpop/ui-svelte';
  import { useConfirm } from '../stores/confirm.svelte';
  import { useCurate } from '../stores/curate.svelte';
  import { useSession } from '../stores/session.svelte';
  import Backdrop from './Backdrop.svelte';
  let { onclose }: { onclose?: () => void } = $props();
  let q = $state<StaffQueue | null>(null);
  let err = $state<string | null>(null);
  async function load() {
    try {
      q = await StudioApi.queue();
      err = null;
    } catch {
      err = 'Could not load the queue';
    }
  }
  onMount(() => void load());
  const s = useSession();
  const c = useCurate();
  const confirm = useConfirm();
  let notice = $state<string | null>(null);
  // one row per job: one that moves on while the server reads its lists can be in two of them (the later one holds)
  const jobs = $derived(q ? [...new Map([...(q.running ? [q.running] : []), ...q.queued, ...q.recent].map((j) => [j.job_id, j])).values()] : []);
  const finished = (j: StaffJob) => j.status === 'done' || j.status === 'fulfilled';
  const ended = (j: StaffJob) => finished(j) || j.status === 'failed';
  const name = (j: StaffJob) => j.pet_name || 'this figurine';
  // a batch's figurines are seen in Review; these are the ones with a progress and a result screen
  const opens = (j: StaffJob) => j.kind === 'pipeline' || j.kind === 'bespoke';
  async function act(what: () => Promise<unknown>, done: string, failed: string) {
    notice = null;
    try {
      await what();
      await load();
      notice = done;
    } catch {
      err = failed;
    }
  }
  const open = (j: StaffJob) => c.guard(async () => {
    if (await s.openJob(j.job_id)) onclose?.();
    else err = `Could not open ${name(j)}`;
  });
  const run = (j: StaffJob) => act(() => StudioApi.retry(j.job_id), `${j.pet_name || 'The figurine'} is in the queue again`, `Could not run ${name(j)} again`);
  function retry(j: StaffJob) {
    if (!finished(j)) return void run(j);
    confirm.ask({
      title: `Make ${name(j)} again?`,
      body: `It already finished. This makes a new figurine from the start${j.genai_profile ? ` on ${j.genai_profile}` : ''}, and a paid service charges credits for it again.`,
      actions: [{ label: 'Make it again', testId: 'confirm-retry', run: () => run(j) }],
    });
  }
  const reprint = (j: StaffJob) => void act(() => StudioApi.fulfil(j.job_id), `${j.pet_name || 'The figurine'} is sent to print`, `Could not reprint ${name(j)}`);
</script>

<Backdrop testId="staff-panel">
  <div class="max-h-full w-full max-w-5xl overflow-y-auto rounded-tile bg-paper p-6 shadow-soft md:p-10">
    <div class="mb-6 flex items-center justify-between gap-4">
      <h2 class="font-display text-3xl font-semibold">Studio queue</h2>
      <PButton variant="soft" testId="staff-close" onclick={() => onclose?.()}>Close</PButton>
    </div>
    {#if !q}
      <p class="text-lg text-muted">{err ?? 'Loading…'}</p>
    {:else}
      <div class="text-base md:text-lg" data-testid="staff-queue">
        <p class="mb-4">
          Mode <b>{q.mode}</b> · GPU <b>{q.gpu.name}</b> · {q.gpu.temp_c ?? '–'} °C · running {q.running ? q.running.pet_name : 'nothing'} · {q.queued.length} queued
        </p>
        {#if err}<p class="mb-3 font-semibold text-accent2" data-testid="queue-error">{err}</p>{/if}
        {#if notice}<p class="mb-3 font-semibold text-ink" data-testid="queue-notice">{notice}</p>{/if}
        <div class="overflow-x-auto">
          <table class="w-full min-w-[40rem] text-left">
            <thead class="text-muted">
              <tr><th></th><th>Pet</th><th>By</th><th>Status</th><th>Fallback</th><th>Time</th><th></th></tr>
            </thead>
            <tbody>
              {#each jobs as j (j.job_id)}
                <tr class="border-t border-line">
                  <td>{#if j.thumbnail_url}<img src={j.thumbnail_url} alt="" class="h-12 w-12 object-contain" />{/if}</td>
                  <td>{j.pet_name}</td>
                  <td>{j.kind === 'bespoke' ? `${j.requested_by} (bespoke)` : j.requested_by}</td>
                  <td>{j.status}</td>
                  <td>{j.fallback}</td>
                  <td>{j.total_ms ? `${Math.round(j.total_ms / 1000)} s` : '–'}</td>
                  <td class="flex gap-2 py-2">
                    {#if opens(j)}
                      <button class="hit rounded-full bg-card px-3 py-1 shadow-soft" data-testid="queue-open-{j.job_id}" onclick={() => open(j)}>Open</button>
                    {/if}
                    {#if ended(j)}
                      <button class="hit rounded-full bg-card px-3 py-1 shadow-soft" data-testid="queue-retry-{j.job_id}" onclick={() => retry(j)}>Retry</button>
                    {/if}
                    {#if finished(j)}
                      <button class="hit rounded-full bg-card px-3 py-1 shadow-soft" onclick={() => reprint(j)}>Reprint</button>
                    {/if}
                  </td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
      </div>
    {/if}
  </div>
</Backdrop>
