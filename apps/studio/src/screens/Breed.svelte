<script lang="ts">
  // One-off figurine, step 2: breed, searched with the system keyboard.
  import { onDestroy, untrack } from 'svelte';
  import { StudioApi } from '@petpop/core';
  import type { Breed } from '@petpop/core';
  import { PTitle, Tile } from '@petpop/ui-svelte';
  import { useSession } from '../stores/session.svelte';
  const s = useSession();
  let q = $state('');
  let items = $state<Breed[]>([]);
  let timer = 0;
  let seq = 0;
  $effect.pre(() => {
    const [species, query] = [s.species, q];
    untrack(() => {
      clearTimeout(timer);
      const mine = ++seq;
      timer = window.setTimeout(() => {
        StudioApi.breeds(species ?? 'dog', query).then((r) => mine === seq && (items = r.items)).catch(() => undefined);
      }, 120);
    });
  });
  onDestroy(() => clearTimeout(timer));
</script>

<div class="mx-auto flex h-full max-w-6xl flex-col px-4 pt-6 md:px-8 md:pt-8">
  <PTitle sub="Search or pick. Not sure? Pick Mixed.">Which breed?</PTitle>
  <input bind:value={q} placeholder="🔍  Search breeds" maxlength="30" data-testid="breed-search" autocomplete="off"
    class="mb-4 w-full rounded-tile border-4 border-line bg-card px-4 py-3 text-lg outline-none focus:border-accent md:text-xl" />
  <div class="no-scrollbar grid min-h-0 flex-1 auto-rows-[8.5rem] grid-cols-[repeat(auto-fill,minmax(9rem,1fr))] gap-3 overflow-y-auto pb-6" data-testid="breed-grid">
    {#each items as b (b.id)}
      <Tile label={b.label} testId="breed-{b.id}" dashed={b.id === 'mixed'} onclick={() => s.chooseBreed(b)}>
        <span class="text-5xl" aria-hidden="true">{b.id === 'mixed' ? '❓' : s.species === 'cat' ? '🐈' : '🐕'}</span>
      </Tile>
    {/each}
    {#if items.length === 0}<p class="col-span-full text-lg text-muted">No breed matches “{q}”. Try Mixed / not sure.</p>{/if}
  </div>
</div>
