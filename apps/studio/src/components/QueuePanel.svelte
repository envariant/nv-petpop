<script lang="ts">
  // The studio queue: what is running, what waits, the last 20 jobs with retry and reprint.
  import { onMount } from 'svelte';
  import { StudioApi } from '@petpop/core';
  import type { StaffQueue } from '@petpop/core';
  import { PButton } from '@petpop/ui-svelte';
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
  const retry = (id: string) => void StudioApi.retry(id).then(load);
  const reprint = (id: string) => void StudioApi.fulfil(id).then(load);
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
        <div class="overflow-x-auto">
          <table class="w-full min-w-[40rem] text-left">
            <thead class="text-muted">
              <tr><th></th><th>Pet</th><th>By</th><th>Status</th><th>Fallback</th><th>Time</th><th></th></tr>
            </thead>
            <tbody>
              {#each q.recent as j (j.job_id)}
                <tr class="border-t border-line">
                  <td>{#if j.thumbnail_url}<img src={j.thumbnail_url} alt="" class="h-12 w-12 object-contain" />{/if}</td>
                  <td>{j.pet_name}</td>
                  <td>{j.kind === 'bespoke' ? `${j.requested_by} (bespoke)` : j.requested_by}</td>
                  <td>{j.status}</td>
                  <td>{j.fallback}</td>
                  <td>{j.total_ms ? `${Math.round(j.total_ms / 1000)} s` : '–'}</td>
                  <td class="flex gap-2 py-2">
                    <button class="hit rounded-full bg-card px-3 py-1 shadow-soft" onclick={() => retry(j.job_id)}>Retry</button>
                    {#if j.status === 'done' || j.status === 'fulfilled'}
                      <button class="hit rounded-full bg-card px-3 py-1 shadow-soft" onclick={() => reprint(j.job_id)}>Reprint</button>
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
