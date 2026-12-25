<script lang="ts">
  import { PSection, Tile } from '@petpop/ui-svelte';
  import { MAX_LAYERS, useDesign } from '../../stores/design.svelte';
  import Swatches from './Swatches.svelte';
  import { FUR, FUR_ROW } from './palettes';
  const d = useDesign();
  const c = $derived(d.composition!);
  const patterns = $derived(d.manifest().pattern_layers);
  const on = $derived(new Set(c.layers.map((l) => l.pattern_id)));
  const pattern = (id: string) => patterns.find((p) => p.id === id)!;
</script>

<PSection title="Coat colour" testId="base-colour">
  <Swatches value={c.base_colour} options={FUR} perRow={FUR_ROW} testId="base" onpick={d.setBase} />
</PSection>
<PSection title={`Markings (${c.layers.length}/${MAX_LAYERS})`}>
  <div class="grid grid-cols-[repeat(auto-fill,minmax(5.5rem,1fr))] gap-2" data-testid="pattern-tiles">
    {#each patterns as p (p.id)}
      <Tile label={p.name} selected={on.has(p.id)} testId="pattern-{p.id}" onclick={() => d.toggleLayer(p.id)}>
        <img src={d.lib!.url(p.thumbnail)} alt="" class="h-14 w-14 object-contain" draggable="false" />
      </Tile>
    {/each}
  </div>
</PSection>
{#each c.layers as l (l.pattern_id)}
  <div class="mb-4 rounded-tile bg-card p-3 shadow-soft" data-testid="layer-{l.pattern_id}">
    <div class="mb-2 flex items-center gap-3">
      <span class="w-24 font-display text-lg md:w-28 md:text-xl">{pattern(l.pattern_id).name}</span>
      <input type="range" min={pattern(l.pattern_id).coverage.min} max={pattern(l.pattern_id).coverage.max} step="0.01" value={l.coverage}
        class="h-10 flex-1 accent-[rgb(var(--pp-accent))]" aria-label="{pattern(l.pattern_id).name} coverage" data-testid="coverage-{l.pattern_id}"
        oninput={(e) => d.setCoverage(l.pattern_id, Number(e.currentTarget.value))} />
    </div>
    <Swatches value={l.colour} options={FUR} perRow={FUR_ROW} testId="layer-colour-{l.pattern_id}" size="2.25rem" onpick={(hex) => d.setLayerColour(l.pattern_id, hex)} />
  </div>
{/each}
