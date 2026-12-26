<script lang="ts">
  // The result page /r/:token, opened from the QR code (public, signed, expires in 7 days).
  import { onMount } from 'svelte';
  import { KioskApi } from '@petpop/core';
  import type { ResultPage } from '@petpop/core';
  import { GlbView } from '@petpop/ui-svelte';
  let { token }: { token: string } = $props();
  let page = $state<ResultPage | null>(null);
  let err = $state<string | null>(null);
  onMount(() => {
    KioskApi.result(token).then((p) => (page = p)).catch((e: { status?: number }) => (err = e.status === 410 ? 'This link has expired.' : 'We could not find this figurine.'));
  });
</script>

<div class="kiosk flex min-h-full flex-col items-center overflow-y-auto px-6 py-10" data-theme="candy" data-testid="phone-result">
  <div class="font-display text-5xl font-semibold">Pet<span class="text-accent">Pop</span></div>
  {#if err}<p class="mt-10 text-xl">{err}</p>{/if}
  {#if page}
    <h1 class="mt-6 font-display text-4xl">{page.pet_name ?? 'Your pet'}</h1>
    <p class="text-lg text-muted">{page.breed_label}</p>
    <div class="my-6 h-[60vh] w-full max-w-md rounded-[28px] bg-card shadow-soft">
      <GlbView url={page.glb_url} interactive fallbackImage={page.thumbnail_url ?? undefined} />
    </div>
    <a class="rounded-full bg-accent px-8 py-4 font-display text-2xl text-on-accent" href={page.glb_url} download="{page.pet_name ?? 'petpop'}.glb">Download 3D file</a>
    <p class="mt-4 text-sm text-muted">Link expires {new Date(page.expires_at).toLocaleDateString()}</p>
  {/if}
</div>
