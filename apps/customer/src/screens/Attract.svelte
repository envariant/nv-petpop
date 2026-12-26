<script lang="ts">
  // The start: an attract loop of finished figurines on a kiosk, a welcome on phones and desktops.
  import { onDestroy, onMount } from 'svelte';
  import fixtureIndex from '@fixtures/pets/index.json';
  import showcase from '../showcase.json';
  import { assetUrl } from '@petpop/core';
  import { GlbView, isKiosk } from '@petpop/ui-svelte';
  import { useSession } from '../stores/session.svelte';
  const s = useSession();
  const SHOWCASE = showcase.pets.map((id) => fixtureIndex.pets.find((p) => p.id === id)!);
  let i = $state(0);
  let t = 0;
  onMount(() => (t = window.setInterval(() => (i = (i + 1) % SHOWCASE.length), 6000)));
  onDestroy(() => clearInterval(t));
  const pet = $derived(SHOWCASE[i]);
  const BREEDS: Record<string, string> = showcase.breeds; // as people say them (the fixtures hold breed ids)
</script>

<!-- Portrait: title, figure, caption, button in a column. Landscape: the words on the left, the figure on the right. -->
<button data-testid="attract" class="flex h-full w-full flex-col items-center gap-4 px-6 py-8 text-center landscape:md:flex-row landscape:md:px-16 landscape:md:text-left" onclick={() => s.start()}>
  <div class="contents landscape:md:flex landscape:md:flex-1 landscape:md:flex-col landscape:md:items-start landscape:md:justify-center landscape:md:gap-6">
    <div class="order-1">
      <div class="font-display text-6xl font-semibold tracking-tight md:text-7xl">Pet<span class="text-accent">Pop</span></div>
      <p class="mt-3 text-xl text-muted md:text-2xl">Your pet, as a tiny collectible figure</p>
    </div>
    <p class="order-3 text-lg text-muted md:text-xl" data-testid="attract-caption" aria-live="polite">{pet.pet_name} the {BREEDS[pet.id]}</p>
    <div class="pulse order-4 rounded-full bg-accent px-10 py-4 font-display text-3xl font-semibold text-on-accent shadow-soft">
      {isKiosk ? 'Tap to make yours' : 'Make yours'}
    </div>
  </div>
  <div class="relative order-2 min-h-0 w-full flex-1 landscape:md:h-full">
    <!-- a new figure for each pet (GlbView has no wrapper element to fade, so it swaps without one) -->
    {#key pet.id}
      <GlbView url={assetUrl(`fixtures/${pet.id}/figure.glb`)} fallbackImage={assetUrl(`fixtures/${pet.id}/thumbnail.png`)} spin />
    {/key}
  </div>
</button>
