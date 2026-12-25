<script lang="ts">
  // Sign in or create an account: Apple, Google (in the app and the browser, not on a shared kiosk), or a
  // six-digit code sent to an email or phone. The first sign-in to an address creates its account.
  import { onMount, untrack } from 'svelte';
  import type { Channel } from '@petpop/core';
  import { PButton, TextEntry, cx, isKiosk } from '@petpop/ui-svelte';
  import { useAccount } from '../../stores/account.svelte';
  let { channel: givenChannel, to: givenTo, ondone }: { channel?: Channel; to?: string; ondone?: () => void } = $props();
  const a = useAccount();
  // the given address (checkout) is where it starts; from then on the form keeps its own
  const given = untrack(() => ({ channel: givenChannel, to: givenTo }));
  let step = $state<'choose' | 'to' | 'code'>(given.channel && given.to ? 'to' : 'choose');
  let channel = $state<Channel>(given.channel ?? 'email');
  let to = $state(given.to ?? '');
  let code = $state('');
  let sentTo = $state('');
  let devCode = $state<string | null>(null);
  const providers = $derived(isKiosk ? [] : (['apple', 'google'] as const).filter((p) => a.config?.[`${p}_client_id`]));

  function pick(c: Channel) {
    channel = c;
    to = '';
    step = 'to';
  }
  async function send() {
    const r = await a.sendCode(channel, to);
    if (!r) return;
    sentTo = r.to;
    devCode = r.dev_code ?? null;
    code = '';
    step = 'code';
  }
  async function verify() {
    if (await a.verify(channel, to, code)) ondone?.();
  }
  async function provider(p: 'apple' | 'google') {
    if (await a.withProvider(p)) ondone?.();
  }
  onMount(() => given.channel && given.to && void send()); // given an address (checkout): straight to its code
</script>

<div class="flex w-full flex-col gap-3" data-testid="signin">
  {#if step === 'choose'}
    {#each providers as p (p)}
      <button data-testid="signin-{p}" disabled={a.busy}
        class={cx('press hit flex items-center justify-center gap-3 rounded-tile px-4 py-3 font-display text-lg font-semibold shadow-soft', p === 'apple' ? 'bg-ink text-paper' : 'bg-card text-ink')}
        onclick={() => provider(p)}>
        <span aria-hidden="true">{p === 'apple' ? '' : 'G'}</span> Continue with {p === 'apple' ? 'Apple' : 'Google'}
      </button>
    {/each}
    <PButton variant="soft" testId="signin-email" onclick={() => pick('email')}>Continue with email</PButton>
    <PButton variant="soft" testId="signin-phone" onclick={() => pick('phone')}>Continue with phone</PButton>
  {:else if step === 'to'}
    <p class="text-base text-muted">{channel === 'email' ? 'Your email' : 'Your mobile number'}: we send you a six-digit code.</p>
    <TextEntry bind:value={to} placeholder={channel === 'email' ? 'you@example.com' : '9123 4567'} testId="signin-to" maxLength={80}
      doneLabel={a.busy ? 'Sending…' : 'Send code'} compact capitalize={false} contact inputType={channel === 'email' ? 'email' : 'tel'} ondone={send} />
    <button class="self-start text-base text-muted underline" data-testid="signin-back" onclick={() => (step = 'choose')}>‹ Other ways to sign in</button>
  {:else}
    <p class="text-base text-muted">We sent a code to <b>{sentTo || to}</b>.</p>
    {#if devCode}<p class="text-sm text-muted" data-testid="signin-dev-code">Development server: the code is <b>{devCode}</b></p>{/if}
    <TextEntry bind:value={code} placeholder="123456" testId="signin-code" maxLength={6} doneLabel={a.busy ? 'Checking…' : 'Sign in'}
      compact capitalize={false} contact inputType="text" ondone={verify} />
    <button class="self-start text-base text-muted underline" data-testid="signin-resend" onclick={send}>Send a new code</button>
  {/if}
  {#if a.error}<p class="text-base font-semibold text-accent2" data-testid="signin-error">{a.error}</p>{/if}
</div>
