<script lang="ts">
  // The five-tap ops panel on a kiosk (BRIEF Section 17): release version, health, reprint; no generation controls.
  import { onMount } from 'svelte';
  import { KioskApi } from '@petpop/core';
  import type { KioskOps } from '@petpop/core';
  import { PButton, TextEntry } from '@petpop/ui-svelte';
  import Backdrop from './Backdrop.svelte';
  let { onclose }: { onclose?: () => void } = $props();
  let pin = $state(''); // asked for each time and never stored: the kiosk is in customers' hands
  let ops = $state<KioskOps | null>(null);
  let err = $state<string | null>(null);
  let reprinted = $state<string | null>(null);
  async function load() {
    try {
      ops = await KioskApi.ops(pin);
      err = null;
    } catch {
      err = 'PIN not accepted';
      ops = null;
    }
  }
  /** An order whose print could not be prepared has nothing to reprint: prepare it again, under the same ticket. */
  async function prepare(id: string) {
    try {
      await KioskApi.exportComposition(id);
      ops = await KioskApi.ops(pin);
      err = null;
    } catch {
      err = 'Could not prepare it again';
    }
  }
  let told = $state<string | null>(null);
  async function ready(id: string) {
    try {
      await KioskApi.orderReady(pin, id); // the customer is told: push, email or SMS
      told = id;
    } catch {
      err = 'Could not tell the customer';
    }
  }
  async function reprint(id: string) {
    try {
      await KioskApi.reprint(pin, id);
      reprinted = id;
    } catch {
      err = 'Reprint failed';
    }
  }
  onMount(() => {
    try {
      localStorage.removeItem('pp-staff-token'); // earlier versions kept the PIN here
    } catch {
      /* storage may be blocked */
    }
  });
</script>

<Backdrop testId="staff-panel">
  <div class="mb-6 flex items-center justify-between">
    <h2 class="font-display text-3xl font-semibold md:text-4xl">Kiosk</h2>
    <PButton variant="soft" testId="staff-close" onclick={() => onclose?.()}>Close</PButton>
  </div>
  {#if !ops}
    <div>
      <TextEntry bind:value={pin} placeholder="Staff PIN" testId="staff-token" mask doneLabel="Open" compact capitalize={false} contact ondone={load} />
      {#if err}<p class="my-3 text-lg text-accent2">{err}</p>{/if}
    </div>
  {:else}
    {#if err}<p class="mb-3 text-lg text-accent2" data-testid="staff-error">{err}</p>{/if}
    <dl class="grid grid-cols-2 gap-y-2 text-lg md:text-xl" data-testid="staff-ops">
      <dt class="text-muted">Kiosk</dt><dd>{ops.kiosk_id}</dd>
      <dt class="text-muted">Library release</dt><dd data-testid="ops-release">{Object.values(ops.releases).join(', ') || 'none loaded'}</dd>
      <dt class="text-muted">API</dt><dd>{ops.api_version} ({ops.mode})</dd>
      <dt class="text-muted">Exports</dt><dd>{ops.exports_running} running · {ops.exports_queued} queued</dd>
      <dt class="text-muted">Make it unique</dt><dd>{ops.bespoke_enabled ? 'on' : 'off'}</dd>
      <dt class="col-span-2 mt-4 font-display text-2xl font-semibold text-ink">Recent orders</dt>
      {#if ops.orders.length === 0}<dd class="col-span-2 text-muted">No orders yet</dd>{/if}
      {#each ops.orders as o (o.composition_id)}
        <dd class="col-span-2 flex items-center justify-between gap-4" data-testid="ops-order-{o.ticket}">
          <span><b>{o.ticket}</b> · {o.pet_name || 'unnamed'} · {o.status}</span>
          {#if o.status === 'failed'}
            <PButton variant="soft" testId="prepare-{o.ticket}" onclick={() => prepare(o.composition_id)}>Prepare again</PButton>
          {:else}
            <PButton variant="soft" disabled={o.status !== 'ready'} testId="reprint-{o.ticket}" onclick={() => reprint(o.composition_id)}>{reprinted === o.composition_id ? 'Sent ✓' : 'Reprint'}</PButton>
            <PButton variant="soft" disabled={o.status !== 'ready'} testId="ready-{o.ticket}" onclick={() => ready(o.composition_id)}>{told === o.composition_id ? 'Told ✓' : 'Ready'}</PButton>
          {/if}
        </dd>
      {/each}
    </dl>
  {/if}
</Backdrop>
