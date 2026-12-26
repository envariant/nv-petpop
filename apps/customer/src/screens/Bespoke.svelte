<script lang="ts">
  // "Make it unique" (KIOSK_BESPOKE): the design goes to the studio as a bespoke job's starting point, and the customer
  // gets a ticket and a "we'll message you" promise, never a Generating screen.
  import { PButton, PTitle, TextEntry } from '@petpop/ui-svelte';
  import { useSession } from '../stores/session.svelte';
  const s = useSession();
  let contact = $state('');
  let busy = $state(false);
  async function send() {
    if (busy) return;
    busy = true;
    try {
      await s.requestBespoke(contact);
    } finally {
      busy = false;
    }
  }
</script>

{#if s.bespoke}
  <div class="flex h-full flex-col items-center justify-center gap-6 px-6 text-center" data-testid="bespoke-accepted">
    <div class="text-7xl">💌</div>
    <PTitle sub={s.bespoke.message}>We're on it!</PTitle>
    <div class="rounded-tile bg-accent px-6 py-3 font-display text-2xl text-on-accent md:text-3xl" data-testid="bespoke-ticket">Ticket <b>{s.bespoke.ticket}</b></div>
    <PButton testId="bespoke-done" onclick={() => s.reset()}>Done</PButton>
  </div>
{:else}
  <div class="mx-auto flex h-full max-w-3xl flex-col px-4 pb-4 pt-2 md:px-8" data-testid="bespoke">
    <PTitle sub="Our studio sculpts a one-off figure from your design. It takes a while, so we'll message you when it's ready.">Make it unique</PTitle>
    <p class="mb-2 text-base text-muted md:text-lg">Phone or email (optional; staff can also look it up by ticket)</p>
    <TextEntry bind:value={contact} placeholder="07700 900123" testId="bespoke-contact" maxLength={80} doneLabel={busy ? 'Sending…' : 'Send'} compact capitalize={false} contact inputType="email" ondone={send} />
    {#if s.error}<p class="mt-4 text-lg font-semibold text-danger" data-testid="bespoke-error">{s.error}</p>{/if}
    <PButton variant="ghost" class="mt-auto self-start" testId="bespoke-back" onclick={() => s.go('design')}>‹ Back to design</PButton>
  </div>
{/if}
