<script lang="ts">
  // The coat colour and the markings of a whole figure. A marking that is on has its own card in the row under its tile:
  // how much of it there is, and its colour; one card shows its colours at a time, so the panel stays short.
  import { PSection, Tile } from '@petpop/ui-svelte';
  import { MAX_LAYERS, useDesign } from '../../stores/design.svelte';
  import ColourToggle from './ColourToggle.svelte';
  import Swatches from './Swatches.svelte';
  import { FUR, FUR_ROW } from './palettes';
  const d = useDesign();
  const c = $derived(d.composition!);
  const patterns = $derived(d.manifest().pattern_layers);
  const on = $derived(new Set(c.layers.map((l) => l.pattern_id)));
  const cards = $derived(c.layers.map((l) => {
    const i = patterns.findIndex((p) => p.id === l.pattern_id);
    return { l, p: patterns[i], order: 2 * i + 1 };
  }));
  let open = $state<string | null>(null); // the marking whose colours are shown: the last one switched on
  function toggle(id: string) {
    if (!on.has(id)) open = id;
    d.toggleLayer(id);
  }
</script>

<PSection title="Coat colour" testId="base-colour">
  <Swatches value={c.base_colour} options={FUR} perRow={FUR_ROW} testId="base" onpick={d.setBase} />
</PSection>
<PSection title={`Markings (${c.layers.length}/${MAX_LAYERS})`}>
  <!-- tiles and cards share one grid: `order` puts each card after its tile, and dense packing keeps the row full -->
  <div class="grid grid-flow-row-dense grid-cols-[repeat(auto-fill,minmax(5.5rem,1fr))] gap-2">
    <div class="contents" data-testid="pattern-tiles">
      {#each patterns as p, i (p.id)}
        <div class="grid" style:order={2 * i}>
          <Tile label={p.name} selected={on.has(p.id)} testId="pattern-{p.id}" onclick={() => toggle(p.id)}>
            <img src={d.lib!.url(p.thumbnail)} alt="" class="h-14 w-14 object-contain" draggable="false" />
          </Tile>
        </div>
      {/each}
    </div>
    {#each cards as { l, p, order } (l.pattern_id)}
      <div class="col-span-full rounded-tile bg-card p-3 shadow-soft" style:order={order} data-testid="layer-{l.pattern_id}">
        <div class="flex items-center gap-3">
          <span class="w-20 shrink-0 font-display text-base leading-tight md:w-28 md:text-lg">{p.name}</span>
          <input type="range" min={p.coverage.min} max={p.coverage.max} step="0.01" value={l.coverage}
            class="h-10 min-w-0 flex-1 accent-[rgb(var(--pp-accent))]" aria-label="{p.name} coverage" data-testid="coverage-{l.pattern_id}"
            oninput={(e) => d.setCoverage(l.pattern_id, Number(e.currentTarget.value))} />
          <ColourToggle hex={l.colour} name={p.name} open={open === l.pattern_id} testId="layer-colours-{l.pattern_id}"
            onclick={() => (open = open === l.pattern_id ? null : l.pattern_id)} />
        </div>
        {#if open === l.pattern_id}
          <div class="mt-2"><Swatches value={l.colour} options={FUR} perRow={FUR_ROW} testId="layer-colour-{l.pattern_id}" size="2.25rem" onpick={(hex) => d.setLayerColour(l.pattern_id, hex)} /></div>
        {/if}
      </div>
    {/each}
  </div>
</PSection>
