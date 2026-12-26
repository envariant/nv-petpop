<script lang="ts">
  import { label } from '@petpop/core';
  import { REGIONS, sharedWith, type Region } from '@petpop/scene';
  import { Chip, PRow, Tile } from '@petpop/ui-svelte';
  import { useDesign, type ShapeRegion } from '../../stores/design.svelte';
  const d = useDesign();
  const REGION_LABEL: Record<ShapeRegion, string> = { family: 'Body', ears: 'Ears', tail: 'Tail', muzzle: 'Muzzle', head: 'Head', legs: 'Legs' };
  const c = $derived(d.composition!);
  // Part variants belong to one mesh: only this figurine's mesh offers them.
  const own = $derived(d.manifest().region_deltas.filter((p) => p.mesh_id === c.mesh_id));
  const regions = $derived<ShapeRegion[]>(['family', ...REGIONS.filter((r) => own.some((p) => p.region === r))]);
  const shared = $derived(sharedWith(d.manifest(), c.mesh_id, c.breed_id).map((b) => label(b)));
  const items = $derived(
    d.region === 'family'
      ? d.manifest().families.map((f) => ({ id: f.id, name: f.name, thumb: f.thumbnail, selected: c.family_id === f.id, pick: () => void d.setFamily(f.id) }))
      : own.filter((p) => p.region === d.region)
        .map((p) => ({ id: p.id, name: p.name, thumb: p.thumbnail, selected: c.parts[d.region as Region] === p.id, pick: () => d.setPart(d.region as Region, p.id) })),
  );
</script>

<PRow>
  {#each regions as r (r)}
    <Chip selected={d.region === r} testId="region-{r}" onclick={() => (d.region = r)}>{REGION_LABEL[r]}</Chip>
  {/each}
</PRow>
{#if d.region === 'family' && shared.length > 0}
  <p class="mt-2 text-sm opacity-70 md:text-base" data-testid="shared-mesh">
    {shared.length > 3 ? `Our classic ${c.species} shape, shared by many breeds.` : `Shares its shape with ${shared.join(', ')}.`} Colours, markings and a name make it yours.
  </p>
{/if}
<div class="mt-3 grid grid-cols-[repeat(auto-fill,minmax(6.5rem,1fr))] gap-2" data-testid="part-tiles">
  {#each items as it (it.id)}
    <Tile label={it.name} selected={it.selected} testId="part-{it.id}" onclick={() => it.pick()}>
      <img src={d.lib!.url(it.thumb)} alt="" class="h-20 w-20 object-contain" draggable="false" />
    </Tile>
  {/each}
</div>
