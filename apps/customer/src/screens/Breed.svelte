<script lang="ts">
  // Breed search and grid: the on-screen keyboard on a kiosk, the system keyboard otherwise. Each breed shows its
  // thumbnail from the active release, or a silhouette when it has none. Every tile is the same: the
  // picture in a box of fixed height, the breed's short name under it in at most two lines.
  import { onDestroy } from 'svelte';
  import { SvelteSet } from 'svelte/reactivity';
  import { KioskApi } from '@petpop/core';
  import type { Breed } from '@petpop/core';
  import { Keyboard, PTitle, TextDisplay, Tile, isKiosk } from '@petpop/ui-svelte';
  import { useSession } from '../stores/session.svelte';
  const s = useSession();
  let q = $state('');
  let items = $state<Breed[]>([]);
  let typing = $state(false);
  let t = 0;
  let seq = 0;
  // the species and the query, at once and after every change
  $effect.pre(() => {
    const species = s.species ?? 'dog';
    const query = q;
    clearTimeout(t);
    const mine = ++seq;
    t = window.setTimeout(() => {
      KioskApi.breeds(species, query).then((r) => mine === seq && (items = r.items)).catch(() => undefined);
    }, 120);
  });
  onDestroy(() => clearTimeout(t));
  const silhouette = $derived(s.species === 'cat' ? '🐈' : '🐕');
  const broken = new SvelteSet<string>(); // a thumbnail that fails to load shows the silhouette
</script>

<div class="flex h-full flex-col px-4 pb-4 pt-2 md:px-8">
  <PTitle sub="Search or tap. Not sure? Pick Mixed.">Which breed?</PTitle>
  {#if isKiosk}
    <button class="mb-3 text-left" data-testid="breed-search" onclick={() => (typing = true)}>
      <TextDisplay value={q} placeholder="🔍  Search breeds" />
    </button>
  {:else}
    <input bind:value={q} data-testid="breed-search-input" type="search" placeholder="🔍  Search breeds" autocomplete="off"
      class="mb-3 rounded-tile border-4 border-line bg-card px-4 py-3 text-lg text-ink outline-none focus:border-accent md:text-xl" />
  {/if}
  <div class="no-scrollbar min-h-0 flex-1 overflow-y-auto pb-4">
  <div class="grid grid-cols-[repeat(auto-fill,minmax(8.5rem,1fr))] gap-3" data-testid="breed-grid">
    {#each items as b (b.id)}
      <Tile label={b.short_label} fullLabel={b.label} lines={2} testId="breed-{b.id}" dashed={b.id === 'mixed'} onclick={() => s.chooseBreed(b)}>
        <span class="flex h-[5.5rem] w-full shrink-0 items-center justify-center" aria-hidden="true">
          {#if b.thumbnail_url && !broken.has(b.id)}
            <img src={b.thumbnail_url} alt="" draggable="false" loading="lazy"
              class="h-full w-[5.5rem] object-contain" data-testid="breed-thumb-{b.id}" onerror={() => broken.add(b.id)} />
          {:else}
            <span class="text-4xl">{b.id === 'mixed' ? '❓' : silhouette}</span>
          {/if}
        </span>
      </Tile>
    {/each}
    {#if items.length === 0}<p class="col-span-full text-lg text-muted">No breed matches “{q}”. Try Mixed / not sure.</p>{/if}
  </div>
  </div>
  {#if isKiosk && typing}
    <Keyboard bind:value={q} maxLength={30} compact capitalize={false} ondone={() => (typing = false)} />
  {/if}
</div>
