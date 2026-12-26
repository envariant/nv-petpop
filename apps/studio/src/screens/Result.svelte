<script lang="ts">
  // One-off figurine, step 7: the result, a QR to the phone page, send to print, tweak or start again.
  import { Chip, GlbView, PButton, PTitle, QrCode } from '@petpop/ui-svelte';
  import { useSession } from '../stores/session.svelte';
  const s = useSession();
  let clay = $state(false);
  let sending = $state(false);
  const glb = $derived(s.job?.previews.glb ?? s.job?.artefacts.find((a) => a.kind === 'glb')?.url);
  async function send() {
    sending = true;
    try {
      await s.fulfil();
    } finally {
      sending = false;
    }
  }
</script>

{#if s.job}
  <div class="mx-auto flex h-full max-w-6xl flex-col px-4 pb-6 pt-6 md:px-8 md:pt-8" data-testid="result">
    <PTitle sub={s.job.fallback !== 'none' ? 'We used our classic figure shape this time; the colours are all yours.' : 'Pinch to zoom, drag to turn.'}>
      Meet {s.job.pet_name ?? 'Your pet'}!
    </PTitle>
    <div class="flex min-h-0 flex-1 flex-col gap-6 md:flex-row">
      <div class="relative min-h-[16rem] flex-1 overflow-hidden rounded-tile bg-card shadow-soft" data-testid="result-viewer">
        {#if glb}<GlbView url={glb} {clay} interactive fallbackImage={s.job.previews.thumbnail} />{/if}
        <div class="absolute right-4 top-4 flex gap-2">
          <Chip selected={!clay} testId="toggle-textured" onclick={() => (clay = false)}>Painted</Chip>
          <Chip selected={clay} testId="toggle-clay" onclick={() => (clay = true)}>Clay</Chip>
        </div>
      </div>
      <div class="flex shrink-0 flex-col gap-4 md:w-72">
        <div class="flex items-center gap-4 md:flex-col md:items-start">
          <div class="rounded-3xl bg-white p-3 shadow-soft" data-testid="result-qr">{#if s.job.result_url}<QrCode value={s.job.result_url} size={160} />{/if}</div>
          <p class="text-base text-muted md:text-lg">Scan to open {s.job.pet_name ?? 'Your pet'} on your phone.</p>
        </div>
        {#if s.ticket}
          <div class="rounded-tile bg-accent p-4 font-display text-2xl text-on-accent" data-testid="ticket">Sent to print! Ticket <b>{s.ticket}</b></div>
        {:else}
          <PButton disabled={sending} testId="send-to-print" onclick={send}>{sending ? 'Sending…' : 'Send to print'}</PButton>
        {/if}
        <div class="mt-auto flex justify-between gap-2">
          <PButton variant="soft" testId="tweak" onclick={() => s.tweak()}>Tweak</PButton>
          <PButton variant="ghost" testId="start-over" onclick={() => s.clearFigure()}>New figurine</PButton>
        </div>
      </div>
    </div>
  </div>
{/if}
