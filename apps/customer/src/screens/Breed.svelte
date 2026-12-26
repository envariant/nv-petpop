<script lang="ts">
  // Breed search and grid: the on-screen keyboard on a kiosk, the system keyboard otherwise. Each breed shows its
  // thumbnail from the active release, or a silhouette when it has none. Every tile is the same: the
  // picture in a box of fixed height, the breed's short name under it in at most two lines. Mixed comes first, and is
  // offered when a search finds nothing; the letter buttons jump down the full list.
  import { onDestroy } from 'svelte';
  import { SvelteSet } from 'svelte/reactivity';
  import { KioskApi } from '@petpop/core';
  import type { Breed } from '@petpop/core';
  import { Keyboard, PTitle, ScrollArea, TextDisplay, Tile, isKiosk } from '@petpop/ui-svelte';
  import { useDesign } from '../stores/design.svelte';
  import { useSession } from '../stores/session.svelte';
  const s = useSession();
  const d = useDesign();
  let q = $state('');
  let items = $state<Breed[]>([]);
  let mixed = $state<Breed | null>(null);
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
      KioskApi.breeds(species, query).then((r) => {
        if (mine !== seq) return;
        items = r.items;
        mixed = r.items.find((b) => b.id === 'mixed') ?? (mixed?.species === species ? mixed : null);
      }).catch(() => undefined);
    }, 120);
  });
  onDestroy(() => clearTimeout(t));
  const shown = $derived.by(() => {
    const rest = items.filter((b) => b.id !== 'mixed').sort((a, b) => a.short_label.localeCompare(b.short_label));
    const first = items.find((b) => b.id === 'mixed') ?? (rest.length ? null : mixed);
    return first ? [first, ...rest] : rest;
  });
  /** The full list in up to five stretches of letters of about the same length, each with the breed it starts at. */
  const jumps = $derived.by(() => {
    const rest = shown.filter((b) => b.id !== 'mixed');
    if (q || rest.length < 30) return [];
    const letters = new Map<string, Breed[]>();
    for (const b of rest) {
      const l = b.short_label[0].toUpperCase();
      letters.set(l, [...(letters.get(l) ?? []), b]);
    }
    const out: { from: string; to: string; id: string; n: number }[] = [];
    for (const [l, bs] of letters) {
      const last = out[out.length - 1];
      if (last && (last.n < rest.length / 5 || out.length === 5)) {
        last.to = l;
        last.n += bs.length;
      } else out.push({ from: l, to: l, id: bs[0].id, n: bs.length });
    }
    return out;
  });
  const jump = (id: string) => document.querySelector(`[data-testid="breed-${id}"]`)?.scrollIntoView({ block: 'start', behavior: 'smooth' });
  const kept = $derived(d.touched && d.active?.species === s.species ? shown.find((b) => b.id === d.active?.breed_id) : null);
  const silhouette = $derived(s.species === 'cat' ? '🐈' : '🐕');
  const broken = new SvelteSet<string>(); // a thumbnail that fails to load shows the silhouette
</script>

<div class="flex h-full flex-col px-4 pb-4 pt-2 md:px-8">
  <PTitle sub={kept ? `Your ${kept.short_label} is kept until you pick another breed.` : 'Search or tap. Not sure? Pick Mixed.'}>Which breed?</PTitle>
  {#if isKiosk}
    <button class="mb-3 text-left" data-testid="breed-search" onclick={() => (typing = true)}>
      <TextDisplay value={q} placeholder="🔍  Search breeds" />
    </button>
  {:else}
    <input bind:value={q} data-testid="breed-search-input" type="search" placeholder="🔍  Search breeds" autocomplete="off"
      class="mb-3 rounded-tile border-4 border-line bg-card px-4 py-3 text-lg text-ink outline-none focus:border-accent md:text-xl" />
  {/if}
  {#if jumps.length}
    <div class="mb-3 flex gap-2" data-testid="breed-jumps">
      {#each jumps as j (j.id)}
        <button class="press hit flex-1 rounded-full bg-card font-display text-base shadow-soft md:text-lg" aria-label="Breeds from {j.from} to {j.to}"
          onclick={() => jump(j.id)}>{j.from === j.to ? j.from : `${j.from}–${j.to}`}</button>
      {/each}
    </div>
  {/if}
  <ScrollArea class="flex-1" inner="pb-4" testId="breed-scroll">
  {#if q && items.length === 0}<p class="mb-3 text-lg text-muted">No breed matches “{q}”.{#if mixed}{' '}Mixed / not sure works for any pet.{/if}</p>{/if}
  <div class="grid grid-cols-[repeat(auto-fill,minmax(8.5rem,1fr))] gap-3" data-testid="breed-grid">
    {#each shown as b (b.id)}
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
  </div>
  </ScrollArea>
  {#if isKiosk && typing}
    <Keyboard bind:value={q} maxLength={30} compact capitalize={false} ondone={() => (typing = false)} />
  {/if}
</div>
