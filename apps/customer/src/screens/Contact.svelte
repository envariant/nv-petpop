<script lang="ts">
  // Checkout: how we tell the customer the figurine is ready. Signed in: the account's own email or phone
  // (or another one for this order). A guest gives an email or a phone, and may create an account with it on the spot
  // (a code proves it is theirs). Then the order is placed and the payment step follows.
  import type { Channel, OrderContact } from '@petpop/core';
  import { Chip, PButton, PRow, PTitle, ScrollArea, TextEntry, isKiosk } from '@petpop/ui-svelte';
  import { useAccount } from '../stores/account.svelte';
  import { useDesign } from '../stores/design.svelte';
  import { useSession } from '../stores/session.svelte';
  import OrderSummary from './OrderSummary.svelte';
  import SignIn from './account/SignIn.svelte';
  const s = useSession();
  const d = useDesign();
  const a = useAccount();
  let channel = $state<Channel>('email');
  let to = $state('');
  let create = $state(false);
  let other = $state(false);
  // the sign-in steps shown in place: a new account's code (then the order goes at once), or an existing account's sign-in
  let signingIn = $state<'create' | 'existing' | null>(null);
  let busy = $state(false);
  let missing = $state(false);
  const placeLabel = $derived(busy ? 'Ordering…' : `Place my order${d.quote ? ` · S$${d.quote.total.amount}` : ''}`);
  const mine = $derived(a.account && (a.account.email || a.account.phone));

  async function place(contact: OrderContact | null) {
    if (busy) return;
    busy = true;
    try {
      await d.placeOrder(s.sessionId, contact);
      if (!d.orderError) s.go('order');
    } finally {
      busy = false;
    }
  }
  async function guest() {
    missing = !to.trim();
    if (missing) return;
    if (create) {
      signingIn = 'create'; // the code step: SignIn sends the code and signs in; then the order goes as the account
      return;
    }
    await place(channel === 'email' ? { email: to } : { phone: to });
  }
  async function signedIn() {
    const placing = signingIn === 'create';
    signingIn = null;
    if (placing) await place(null); // an existing account sees which contact it uses first
  }
</script>

{#if d.active}
  <ScrollArea class="mx-auto h-full max-w-3xl" inner="flex flex-col px-4 pb-4 pt-2 md:px-8" testId="contact">
    <PTitle sub="We'll tell you when it is ready to collect.">How should we reach you?</PTitle>

    {#if !signingIn}<OrderSummary />{/if}
    {#if signingIn}
      <!-- signing in or creating an account (first, so signing in does not swap it out before the order goes) -->
      {#if signingIn === 'create'}<SignIn {channel} {to} ondone={signedIn} />{:else}<SignIn ondone={signedIn} />{/if}
    {:else if a.account && mine && !other}
      <!-- signed in: the account's own contact -->
      <p class="mb-4 text-lg" data-testid="contact-account">We'll tell you at <b>{a.account.email ?? a.account.phone}</b>{isKiosk ? '' : ' and in the app'}.</p>
      <PButton testId="contact-place" disabled={busy} onclick={() => place(null)}>{placeLabel}</PButton>
      <button class="mt-3 self-start text-base text-muted underline" data-testid="contact-other" onclick={() => (other = true)}>Use another email or phone for this order</button>
    {:else}
      <!-- a guest, or another contact for this order -->
      <PRow>
        <Chip selected={channel === 'email'} testId="contact-email" onclick={() => ((channel = 'email'), (missing = false))}>Email</Chip>
        <Chip selected={channel === 'phone'} testId="contact-phone" onclick={() => ((channel = 'phone'), (missing = false))}>Phone</Chip>
      </PRow>
      <div class="mt-3">
        <TextEntry bind:value={to} placeholder={channel === 'email' ? 'you@example.com' : '9123 4567'} testId="contact-to" maxLength={80}
          showDone={false} compact capitalize={false} contact
          inputType={channel === 'email' ? 'email' : 'tel'} oninput={() => (missing = false)} ondone={guest} />
      </div>
      {#if !a.account}
        <label class="mt-3 flex cursor-pointer items-center gap-3 text-base md:text-lg" data-testid="contact-create">
          <input bind:checked={create} type="checkbox" class="h-6 w-6 accent-[rgb(var(--pp-accent))]" data-testid="contact-create-box" />
          Create a PetPop account with it (we'll send you a code)
        </label>
      {/if}
      {#if missing}<p class="mt-3 text-lg font-semibold text-danger" role="alert" data-testid="contact-missing">Type your {channel === 'email' ? 'email' : 'phone number'} first, so we can tell you when it is ready.</p>{/if}
      <PButton class="mt-4 shrink-0" testId="contact-place" disabled={busy} onclick={guest}>{create && !a.account ? 'Send me a code' : placeLabel}</PButton>
      {#if !a.account && !isKiosk}
        <p class="mt-3 text-base text-muted">
          Have an account? <button class="underline" data-testid="contact-signin" onclick={() => (signingIn = 'existing')}>Sign in</button>
        </p>
      {/if}
    {/if}

    {#if d.orderError}<p class="mt-4 text-lg font-semibold text-danger" data-testid="order-error">{d.orderError}</p>{/if}
    <PButton variant="ghost" class="mt-auto self-start" testId="contact-back" onclick={() => (signingIn ? (signingIn = null) : s.go('name'))}>‹ Back</PButton>
  </ScrollArea>
{/if}
