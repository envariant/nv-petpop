<script lang="ts">
  import type { ManualTask } from '@petpop/core';
  import { PButton } from '@petpop/ui-svelte';
  import { useManual } from '../../stores/manual.svelte';
  let { t, slot }: { t: ManualTask; slot: string } = $props();
  const m = useManual();
  let file = $state<File | null>(null);
  const done = $derived((t.filled ?? []).includes(slot));
</script>

<div class="mb-2 flex flex-wrap items-center gap-3 rounded-tile bg-card p-3 text-base shadow-soft md:text-lg" data-testid="manual-slot-{slot}">
  <b class="w-20 capitalize">{slot}</b>
  {#if done}
    <span class="flex-1 font-semibold text-success" data-testid="manual-slot-{slot}-done">received ✓</span>
  {:else}
    <input type="file" accept={t.expects.accept.join(',')} class="min-w-0 flex-1" data-testid="manual-file-{slot}"
      onchange={(e) => (file = e.currentTarget.files?.[0] ?? null)} />
    <PButton disabled={!file || m.busy} testId="manual-submit-{slot}" onclick={() => file && m.submit(file, slot)}>Send</PButton>
  {/if}
</div>
