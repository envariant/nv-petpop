<script lang="ts">
  // Curation: the library. Families (each on its mesh), parts, accessories and pattern layers, with the editor beside
  // the grid on a wide screen and above it on a narrow one.
  import { untrack } from 'svelte';
  import type { ItemKind } from '@petpop/core';
  import { Chip, PRow, PTitle, cx } from '@petpop/ui-svelte';
  import { useCurate } from '../stores/curate.svelte';
  import Notice from '../components/Notice.svelte';
  import Page from '../components/Page.svelte';
  import SpeciesChips from '../components/SpeciesChips.svelte';
  import Editor from './library/Editor.svelte';
  const c = useCurate();
  const KINDS: { kind: ItemKind; title: string }[] = [
    { kind: 'family', title: 'Families' },
    { kind: 'region', title: 'Parts' },
    { kind: 'shell', title: 'Accessories' },
    { kind: 'pattern', title: 'Patterns' },
  ];
  $effect.pre(() => {
    void c.species;
    untrack(() => void c.loadItems());
  });
</script>

<Page testId="library" wide>
  <PTitle sub="Edit names, tags, colours and coverage. Editing a published item starts its next version; publish it to ship it in the next release.">Library</PTitle>
  <Notice error={c.error} notice={c.notice} />
  <div class="mb-4 flex flex-wrap items-center gap-4">
    <SpeciesChips />
    <PRow>{#each KINDS as k (k.kind)}<Chip selected={c.kind === k.kind} testId="kind-{k.kind}" onclick={() => c.guard(() => c.loadItems(k.kind))}>{k.title}</Chip>{/each}</PRow>
  </div>
  <div class="flex flex-col gap-6 lg:flex-row-reverse lg:items-start">
    {#if c.selected}<div class="lg:sticky lg:top-0 lg:w-[30rem] lg:shrink-0"><Editor item={c.selected} /></div>{/if}
    <div class="grid flex-1 grid-cols-[repeat(auto-fill,minmax(9rem,1fr))] gap-3" data-testid="library-items">
      {#each c.items as it (it.id)}
        <button data-testid="item-{it.id}"
          class={cx('hit flex flex-col items-center gap-1 rounded-tile border-4 bg-card p-2 shadow-soft', c.selected?.id === it.id ? 'border-accent' : 'border-transparent')}
          onclick={() => c.selected?.id !== it.id && c.guard(() => (c.selected = it))}>
          {#if it.thumbnail_url}<img src={it.thumbnail_url} alt="" class="h-20 w-20 object-contain" />{/if}
          <span class="w-full truncate text-center font-display text-base">{it.name}</span>
          <span class="text-sm text-muted">v{it.version} · {it.status}</span>
        </button>
      {/each}
    </div>
  </div>
</Page>
