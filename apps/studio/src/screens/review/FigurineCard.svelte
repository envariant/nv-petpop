<script lang="ts">
  import { label } from '@petpop/core';
  import type { BatchFigurine } from '@petpop/core';
  import CandidateRow from './CandidateRow.svelte';
  let { f }: { f: BatchFigurine } = $props();
</script>

<div class="rounded-tile bg-card p-4 shadow-soft" data-testid="fig-{f.job_id}">
  <div class="flex flex-col gap-4 sm:flex-row">
    <div class="h-44 w-full shrink-0 overflow-hidden rounded-tile bg-paper sm:w-44">
      {#if f.turntable_url}
        <video src={f.turntable_url} poster={f.thumbnail_url ?? undefined} autoplay loop muted playsinline class="h-full w-full object-contain"></video>
      {:else if f.thumbnail_url}
        <img src={f.thumbnail_url} alt="" class="h-full w-full object-contain" />
      {:else}
        <div class="flex h-full items-center justify-center text-lg text-muted">{f.stage}…</div>
      {/if}
    </div>
    <div class="flex min-w-0 flex-1 flex-col">
      <span class="font-display text-xl">{label(f.breed_id)} · {f.variant} · seed {f.seed}</span>
      <span class="text-base text-muted">{f.status}{f.error ? ` · ${f.error}` : ''}</span>
      {#each f.candidates as c (c.id)}<CandidateRow {c} />{/each}
    </div>
  </div>
</div>
