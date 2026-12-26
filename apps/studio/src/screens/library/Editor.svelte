<script lang="ts">
  // The item editor: name, tags, breeds on a family (sharing its mesh), colours and coverage; save starts the next
  // version, publish ships it in the next release. Publish saves unsaved edits first; leaving with some asks (curate.guard).
  import { onDestroy, untrack } from 'svelte';
  import { label } from '@petpop/core';
  import type { LibraryItem, LibraryItemPatch } from '@petpop/core';
  import { PButton, PRow, Swatch } from '@petpop/ui-svelte';
  import { useCurate } from '../../stores/curate.svelte';
  import Status from '../../components/Status.svelte';
  let { item }: { item: LibraryItem } = $props();
  const c = useCurate();
  const COLOURS = ['#F4EFE6', '#1E1B1A', '#C8763A', '#8A5A3B', '#E8D8B8', '#6E6A68', '#DD3333', '#3366CC', '#F2C230', '#E04A8A'];
  const COVERAGE = ['min', 'default', 'max'] as const;
  let name = $state('');
  let tags = $state('');
  let colour = $state('');
  let cov = $state({ min: 0, max: 1, default: 0.5 });
  let breeds = $state('');
  // the fields start from each item opened
  $effect.pre(() => {
    const it = item;
    untrack(() => {
      name = it.name;
      tags = it.tags.join(', ');
      colour = it.default_colour ?? '';
      cov = { ...(it.coverage ?? { min: 0, max: 1, default: 0.5 }) };
      breeds = (it.breeds ?? []).join(', ');
    });
  });
  const list = (t: string) => t.split(',').map((x) => x.trim()).filter(Boolean);
  const patch = $derived<LibraryItemPatch>({
    name, tags: list(tags),
    ...(item.kind === 'shell' || item.kind === 'pattern' ? { default_colour: colour } : {}),
    ...(item.kind === 'pattern' ? { coverage: { ...cov } } : {}),
    ...(item.kind === 'family' ? { breeds: list(breeds) } : {}),
  });
  const saved = $derived<LibraryItemPatch>({
    name: item.name, tags: item.tags,
    ...(item.kind === 'shell' || item.kind === 'pattern' ? { default_colour: item.default_colour ?? '' } : {}),
    ...(item.kind === 'pattern' ? { coverage: { ...(item.coverage ?? { min: 0, max: 1, default: 0.5 }) } } : {}),
    ...(item.kind === 'family' ? { breeds: item.breeds ?? [] } : {}),
  });
  const dirty = $derived(JSON.stringify(patch) !== JSON.stringify(saved));
  $effect(() => {
    c.draft = dirty ? patch : null;
  });
  onDestroy(() => (c.draft = null));
  const save = () => c.edit(patch);
  async function publish() {
    if (dirty && !(await c.edit(patch))) return; // not saved: the notice says why, and nothing is published
    await c.publish(item);
  }
  const field = 'w-full rounded-tile border-4 border-line bg-paper px-4 py-2 text-base outline-none focus:border-accent md:text-lg';
</script>

<div class="rounded-tile bg-card p-5 shadow-soft" data-testid="item-editor">
  <div class="mb-4 flex items-center gap-4">
    {#if item.thumbnail_url}<img src={item.thumbnail_url} alt="" class="h-20 w-20 object-contain" />{/if}
    <div class="flex min-w-0 flex-col">
      <span class="truncate font-display text-xl">{item.id}</span>
      <span class="text-base text-muted">version {item.version} of {item.versions.join(', ')} · published {item.published_version ?? 'none'}</span>
    </div>
    <span class="ml-auto"><Status status={item.status} /></span>
  </div>
  <div class="flex flex-col gap-3">
    <input bind:value={name} class={field} data-testid="edit-name" aria-label="Name" />
    <input bind:value={tags} class={field} data-testid="edit-tags" aria-label="Tags" placeholder="tags, comma separated" />
    {#if item.kind === 'family'}<input bind:value={breeds} class={field} data-testid="edit-breeds" aria-label="Breeds" placeholder="breed ids" />{/if}
    {#if item.mesh_id}
      <p class="text-sm text-muted md:text-base" data-testid="item-mesh">
        Mesh {item.mesh_id}{item.shared_with && item.shared_with.length ? ` · shared with ${item.shared_with.map((b) => label(b)).join(', ')}` : ' · not shared'}
      </p>
    {/if}
    {#if item.kind === 'shell' || item.kind === 'pattern'}
      <PRow>
        {#each COLOURS as h (h)}
          <Swatch hex={h} label={h} size="2.5rem" selected={colour.toUpperCase() === h} testId="edit-colour-{h.slice(1)}" onclick={() => (colour = h)} />
        {/each}
      </PRow>
    {/if}
    {#if item.kind === 'pattern'}
      {#each COVERAGE as k (k)}
        <label class="flex items-center gap-3 text-base">
          <span class="w-20">{k}</span>
          <input bind:value={cov[k]} type="range" min="0" max="1" step="0.01" class="flex-1" data-testid="cov-{k}" />
          <span class="w-12">{cov[k].toFixed(2)}</span>
        </label>
      {/each}
    {/if}
    {#if dirty}<p class="text-base font-semibold text-accent2" data-testid="edit-unsaved">Unsaved changes</p>{/if}
    {#if item.qc}<p class="break-all text-sm text-muted">QC: {JSON.stringify(item.qc)}</p>{/if}
  </div>
  <div class="mt-4 flex flex-wrap gap-3">
    <PButton variant="soft" disabled={c.busy} testId="edit-save" onclick={save}>Save</PButton>
    <PButton disabled={c.busy || item.status === 'rejected' || (item.status === 'published' && !dirty)} testId="edit-publish" onclick={publish}>{dirty ? 'Save and publish' : `Publish v${item.version}`}</PButton>
    <PButton variant="ghost" disabled={c.busy || item.published_version === null} testId="edit-unpublish" onclick={() => c.guard(() => c.unpublish(item))}>Unpublish</PButton>
  </div>
</div>
