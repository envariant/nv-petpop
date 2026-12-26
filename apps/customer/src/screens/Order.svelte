<script lang="ts">
  // The order: Stage F runs at once; with payments on the customer pays first, by PayNow (a QR their
  // banking app scans) or by card (HitPay's checkout: opened in the app, a QR to scan on a kiosk), then gets the ticket
  // and the result QR. With payments off the shop takes payment at the counter.
  import { apiUrl } from '@petpop/core';
  import { Chip, FigureView, GlbView, KitFigureView, PButton, PTitle, QrCode, ScrollArea, isKiosk } from '@petpop/ui-svelte';
  import { useDesign } from '../stores/design.svelte';
  import { useSession } from '../stores/session.svelte';
  const s = useSession();
  const d = useDesign();
  const o = $derived(d.order);
  const ready = $derived(o?.status === 'ready');
  const p = $derived(o?.payment ?? null);
  const failed = $derived(o?.status === 'failed');
  const unpaid = $derived(!!s.payment && p?.status !== 'paid');
  const needsPay = $derived(unpaid && !failed); // never take money for a print that could not be prepared
  let retrying = $state(false);
  async function retry() {
    retrying = true;
    try {
      await d.retryOrder();
    } finally {
      retrying = false;
    }
  }
  // what this order costs: its own quote (the figurine and its priced extras), else the session's price
  const price = $derived(d.order?.quote ? `S$${d.order.quote.total.amount}` : s.payment && `S$${s.payment.price.amount}`);
  const busy = $derived((o && o.status !== 'ready' && o.status !== 'failed') || p?.status === 'pending');
  // poll the order while it is being prepared or paid for
  $effect(() => {
    if (!busy) return;
    const t = window.setInterval(() => void d.refreshOrder(), 1500);
    return () => clearInterval(t);
  });
  const openCheckout = () => p?.checkout_url && window.open(p.checkout_url, '_blank', 'noopener');
  const title = $derived.by(() => {
    if (failed) return 'We could not prepare your figurine';
    if (needsPay) return 'Pay to confirm your order';
    return ready ? `${o?.pet_name || 'Your figurine'} is on the way!` : 'Placing your order…';
  });
  const sub = $derived.by(() => {
    if (failed) return 'Your design is safe. Trying again often works.';
    if (needsPay) return `${price} · PayNow or card. We start preparing it now.`;
    return ready ? 'Show this ticket at the counter. Scan the code to keep a copy on your phone.' : (o?.export?.message ?? 'Preparing your order');
  });
</script>

{#if o}
  <div class="flex h-full flex-col items-center gap-4 px-4 pb-4 pt-2 text-center md:px-8 landscape:md:flex-row landscape:md:items-stretch landscape:md:text-left" data-testid="order">
    <div class="relative h-[38%] min-h-[12rem] w-full shrink-0 overflow-hidden rounded-tile bg-card shadow-soft landscape:md:h-full landscape:md:flex-1">
      {#if ready && o.previews.glb}
        <GlbView url={apiUrl(o.previews.glb)} fallbackImage={o.previews.thumbnail ? apiUrl(o.previews.thumbnail) : undefined} spin testId="order-figure" />
      {:else if d.kitMode && d.kit && d.kitComposition}
        <KitFigureView manifest={d.kitManifest()} kit={d.kit} composition={d.kitComposition}
          url={d.fileUrl} spin interactive={false} testId="order-preview" />
      {:else if d.lib && d.composition}
        <FigureView lib={d.lib} composition={d.composition} spin interactive={false} testId="order-preview" />
      {/if}
    </div>
    <ScrollArea class="w-full flex-1 landscape:md:w-[min(42%,30rem)] landscape:md:flex-none" inner="flex flex-col items-center gap-4 landscape:md:items-start landscape:md:justify-center">
      <PTitle {sub}>{title}</PTitle>
      {#if !ready && !failed}
        <div class="h-3 w-full shrink-0 overflow-hidden rounded-full bg-line" data-testid="order-progress">
          <div class="h-full bg-accent transition-all" style:width="{o.export?.pct ?? 5}%"></div>
        </div>
      {/if}
      {#if failed}
        <div class="flex w-full flex-col items-center gap-3 landscape:md:items-start" data-testid="order-failed">
          <p class="text-lg font-semibold text-danger">
            {#if p?.status === 'paid'}
              Your payment went through, and you won't pay again.
            {:else if p?.status === 'pending'}
              Please don't pay yet. If you have just paid, show this ticket to a member of staff.
            {:else if unpaid}
              You have not been charged.
            {/if}
            If it keeps failing, show ticket {o.ticket} to a member of staff.
          </p>
          <PButton disabled={retrying} testId="order-retry" onclick={retry}>{retrying ? 'Trying again…' : 'Try again'}</PButton>
          {#if d.orderError}<p class="text-base font-semibold text-danger" data-testid="order-retry-error">{d.orderError}</p>{/if}
        </div>
      {/if}

      {#if needsPay}
        <!-- payment -->
        <section class="flex w-full flex-col items-center gap-3 landscape:md:items-start" data-testid="order-pay">
          <div class="flex gap-2">
            <Chip selected={p?.method === 'paynow' && p.status === 'pending'} testId="pay-paynow" onclick={() => d.pay('paynow')}>PayNow</Chip>
            <Chip selected={p?.method === 'card' && p.status === 'pending'} testId="pay-card" onclick={() => d.pay('card')}>Card</Chip>
          </div>
          {#if p?.status === 'pending'}
            {#if p.method === 'paynow' && p.qr}
              <div class="flex flex-col items-center gap-2 landscape:md:items-start">
                <div class="rounded-tile bg-white p-3" data-testid="pay-qr"><QrCode value={p.qr} size={180} /></div>
                <p class="text-base text-muted">Scan with your banking app (PayNow).{#if !isKiosk}{' '}<span class="md:hidden">On this phone: screenshot it and open it in your banking app.</span>{/if}</p>
              </div>
            {:else if p.method === 'card' && p.checkout_url}
              <div class="flex flex-col items-center gap-2 landscape:md:items-start">
                {#if isKiosk}
                  <div class="rounded-tile bg-white p-3" data-testid="pay-card-qr"><QrCode value={p.checkout_url} size={160} /></div>
                  <p class="text-base text-muted">Scan to pay by card on your phone.</p>
                {:else}
                  <PButton testId="pay-card-open" onclick={openCheckout}>Pay {price} by card</PButton>
                {/if}
              </div>
            {/if}
            <p class="text-sm text-muted" data-testid="pay-waiting">Waiting for the payment…</p>
            {#if p.provider === 'fake'}
              <PButton variant="soft" testId="pay-simulate" onclick={() => d.simulatePay()}>Simulate payment (test)</PButton>
            {/if}
          {:else if p && p.status !== 'paid'}
            <p class="text-base text-danger" data-testid="pay-retry">That payment did not go through. Choose a way to pay again.</p>
          {/if}
          {#if d.payError}<p class="text-base font-semibold text-danger" data-testid="pay-error">{d.payError}</p>{/if}
        </section>
      {:else}
        <div class="flex w-full flex-wrap items-center justify-center gap-4 landscape:md:justify-start">
          <div class="rounded-tile bg-accent px-6 py-3 font-display text-2xl text-on-accent md:text-3xl" data-testid="order-ticket">Ticket <b>{o.ticket}</b></div>
          {#if ready && o.result_url}
            <div class="rounded-tile bg-white p-3" data-testid="order-qr"><QrCode value={o.result_url} size={140} /></div>
          {/if}
        </div>
      {/if}
      <PButton class="mt-auto w-full shrink-0" variant={needsPay || failed ? 'ghost' : 'primary'} testId="order-done" onclick={() => (needsPay ? s.startOver() : s.reset())}>{needsPay ? 'Cancel' : 'Done'}</PButton>
    </ScrollArea>
  </div>
{/if}
