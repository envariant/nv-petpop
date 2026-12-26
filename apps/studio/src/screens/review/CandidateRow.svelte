<script lang="ts">
  import { label } from '@petpop/core';
  import type { LibraryCandidate } from '@petpop/core';
  import { Chip } from '@petpop/ui-svelte';
  import { useCurate } from '../../stores/curate.svelte';
  import Status from '../../components/Status.svelte';
  import QcLine from './QcLine.svelte';
  let { c }: { c: LibraryCandidate } = $props();
  const cur = useCurate();
  const hero = $derived(c.tags.includes('hero'));
  const toggleHero = () =>
    void cur.decide([{ item_id: c.id, action: c.status === 'rejected' ? 'reject' : 'accept', tags: hero ? c.tags.filter((t) => t !== 'hero') : [...c.tags, 'hero'] }]);
  const publish = () => void cur.publish({ species: cur.batch?.species ?? 'dog', kind: c.kind, id: c.id }).then(() => cur.refreshBatch());
</script>

<div class="flex flex-wrap items-center gap-3 border-t-2 border-line py-2" data-testid="cand-{c.id}">
  {#if c.thumbnail_url}<img src={c.thumbnail_url} alt="" class="h-14 w-14 object-contain" />{/if}
  <div class="flex min-w-[12rem] flex-1 flex-col">
    <span class="truncate font-display text-lg">{c.kind === 'family' ? 'Family on its own mesh' : label(c.region ?? '')}</span>
    <QcLine {c} />
  </div>
  <Status status={c.status} />
  {#if c.status !== 'published'}
    <Chip selected={c.status === 'accepted'} testId="accept-{c.id}" onclick={() => cur.decide([{ item_id: c.id, action: 'accept' }])}>✓ Accept</Chip>
    <Chip selected={c.status === 'rejected'} testId="reject-{c.id}" onclick={() => cur.decide([{ item_id: c.id, action: 'reject' }])}>✕ Reject</Chip>
    <Chip selected={hero} testId="hero-{c.id}" onclick={toggleHero}>★ Hero</Chip>
  {/if}
  {#if c.status === 'accepted'}<Chip testId="publish-{c.id}" onclick={publish}>Publish</Chip>{/if}
</div>
