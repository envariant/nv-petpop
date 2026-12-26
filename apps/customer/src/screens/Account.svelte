<script lang="ts">
  // The customer's account: sign in or create one; then the profile, its email and phone (each unique
  // across accounts, added with a code), Apple and Google, past orders, sign out and deleting the account.
  import { onMount, untrack } from 'svelte';
  import type { Channel } from '@petpop/core';
  import { PButton, PSection, PTitle, ScrollArea, TextEntry } from '@petpop/ui-svelte';
  import { useAccount } from '../stores/account.svelte';
  import { useSession } from '../stores/session.svelte';
  import SignIn from './account/SignIn.svelte';
  const a = useAccount();
  const s = useSession();
  let name = $state(untrack(() => a.account?.name ?? ''));
  let adding = $state<Channel | null>(null);
  let addTo = $state('');
  let addCode = $state('');
  let codeSent = $state<string | null>(null);
  let devCode = $state<string | null>(null);
  let confirmDelete = $state(false);
  // the account, at once and whenever it changes: its name in the field, and its orders
  $effect.pre(() => {
    const acc = a.account;
    untrack(() => {
      name = acc?.name ?? '';
      if (acc) void a.loadOrders();
    });
  });
  onMount(() => !a.config && void a.load());

  function startAdd(c: Channel) {
    adding = c;
    addTo = '';
    addCode = '';
    codeSent = null;
  }
  async function sendAdd() {
    const r = await a.sendCode(adding!, addTo);
    if (r) {
      codeSent = r.to;
      devCode = r.dev_code ?? null;
    }
  }
  async function confirmAdd() {
    if (await a.addContact(adding!, addTo, addCode)) adding = null;
  }
  const CHANNELS = ['email', 'phone'] as const;
  const PROVIDERS = ['apple', 'google'] as const;
  const back = $derived(!s.returnTo ? null : s.returnTo === 'contact' || s.returnTo === 'order' ? 'Back to your order' : 'Back to your figurine');
  const label = (p: string) => (p === 'apple' ? 'Apple' : 'Google');
</script>

<ScrollArea class="mx-auto h-full max-w-3xl" inner="px-4 pb-8 pt-2 md:px-8" testId="account">
  {#if back}<PButton class="mb-3" testId="account-return" onclick={s.leaveAccount}>‹ {back}</PButton>{/if}
  {#if !a.account}
    <PTitle sub="Track your orders, get a message when your figurine is ready, and order again.">Sign in or create an account</PTitle>
    {#if a.notice}<p class="mb-3 text-base font-semibold text-success" data-testid="account-notice">{a.notice}</p>{/if}
    <div class="max-w-md"><SignIn /></div>
  {:else}
    <PTitle sub={a.notice ?? undefined}>Hello{a.account.name ? `, ${a.account.name}` : ''}</PTitle>
    {#if a.error}<p class="mb-3 text-base font-semibold text-danger" data-testid="account-error">{a.error}</p>{/if}
    <PSection title="Name">
      <form class="flex gap-2" onsubmit={(e) => { e.preventDefault(); void a.rename(name); }}>
        <input bind:value={name} maxlength="60" placeholder="Your name" data-testid="account-name"
          class="min-w-0 flex-1 rounded-tile border-4 border-line bg-card px-4 py-2 text-lg outline-none focus:border-accent" />
        <PButton variant="soft" testId="account-name-save" onclick={() => a.rename(name)}>Save</PButton>
      </form>
    </PSection>
    <PSection title="Email and phone" testId="account-contacts">
      {#each CHANNELS as c (c)}
        <div class="mb-2 flex flex-wrap items-center gap-3 text-lg">
          <span class="w-16 text-muted">{c === 'email' ? 'Email' : 'Phone'}</span>
          <b class="min-w-0 flex-1 truncate" data-testid="account-{c}">{(c === 'email' ? a.account.email : a.account.phone) ?? '—'}</b>
          <button class="text-base underline" data-testid="account-add-{c}" onclick={() => startAdd(c)}>{(c === 'email' ? a.account.email : a.account.phone) ? 'Change' : 'Add'}</button>
          {#if c === 'email' ? a.account.email : a.account.phone}
            <button class="text-base text-muted underline" data-testid="account-remove-{c}" onclick={() => a.removeContact(c)}>Remove</button>
          {/if}
        </div>
      {/each}
      {#if adding}
        <div class="mt-2 flex flex-col gap-2 rounded-tile bg-card p-4 shadow-soft" data-testid="account-adding">
          {#if !codeSent}
            <TextEntry bind:value={addTo} placeholder={adding === 'email' ? 'you@example.com' : '9123 4567'} testId="account-add-to" maxLength={80}
              doneLabel="Send code" compact capitalize={false} contact inputType={adding === 'email' ? 'email' : 'tel'} ondone={sendAdd} />
          {:else}
            <p class="text-base text-muted">Enter the code we sent to <b>{codeSent}</b>.</p>
            {#if devCode}<p class="text-sm text-muted" data-testid="account-dev-code">Development server: the code is <b>{devCode}</b></p>{/if}
            <TextEntry bind:value={addCode} placeholder="123456" testId="account-add-code" maxLength={6} doneLabel="Confirm" compact capitalize={false} contact ondone={confirmAdd} />
          {/if}
          <button class="self-start text-base text-muted underline" onclick={() => (adding = null)}>Cancel</button>
        </div>
      {/if}
    </PSection>
    <PSection title="Sign in with" testId="account-providers">
      {#each PROVIDERS as p (p)}
        <div class="mb-2 flex items-center gap-3 text-lg">
          <span class="flex-1">{label(p)}</span>
          {#if a.account.providers.includes(p)}
            <button class="text-base underline" data-testid="account-unlink-{p}" onclick={() => a.unlink(p)}>Unlink</button>
          {:else if a.config?.[`${p}_client_id`]}
            <button class="text-base underline" data-testid="account-link-{p}" onclick={() => a.link(p)}>Link</button>
          {/if}
        </div>
      {/each}
    </PSection>
    <PSection title="Your orders" testId="account-orders">
      {#if !a.orders.length}<p class="text-base text-muted">No orders yet.</p>{/if}
      {#each a.orders as o (o.composition_id)}
        <div class="mb-2 flex items-center gap-3 rounded-tile bg-card p-3 shadow-soft" data-testid="account-order-{o.composition_id}">
          {#if o.thumbnail_url}<img src={o.thumbnail_url} alt="" class="h-12 w-12 object-contain" />{/if}
          <span class="flex-1 text-lg"><b>{o.pet_name || 'Figurine'}</b> · {o.ticket}</span>
          <span class="text-base text-muted">{o.status}</span>
        </div>
      {/each}
    </PSection>
    <div class="mt-6 flex flex-wrap gap-3">
      <PButton variant="soft" testId="account-design" onclick={() => s.start()}>Design a figurine</PButton>
      <PButton variant="ghost" testId="account-sign-out" onclick={() => a.signOut()}>Sign out</PButton>
    </div>
    <div class="mt-8 border-t-2 border-line pt-4">
      {#if !confirmDelete}
        <button class="text-base text-danger underline" data-testid="account-delete" onclick={() => (confirmDelete = true)}>Delete my account</button>
      {:else}
        <div class="flex flex-col gap-2" data-testid="account-delete-confirm-box">
          <p class="text-base">This deletes your account and your sign-in methods. Past orders stay with the shop, without your details.</p>
          <div class="flex gap-3">
            <PButton testId="account-delete-confirm" onclick={() => a.remove()}>Delete it</PButton>
            <PButton variant="ghost" onclick={() => (confirmDelete = false)}>Keep it</PButton>
          </div>
        </div>
      {/if}
    </div>
  {/if}
</ScrollArea>
