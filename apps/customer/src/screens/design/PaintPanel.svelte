<script lang="ts">
  import { Chip, PRow } from '@petpop/ui-svelte';
  import { MAX_STAMPS, SPOT_MM, useDesign } from '../../stores/design.svelte';
  import Swatches from './Swatches.svelte';
  import { FUR, FUR_ROW } from './palettes';
  const d = useDesign();
  const count = $derived(d.active?.stamps?.length ?? 0); // a figure of parts too
  const SIZES = { s: 'Small spot', m: 'Spot', l: 'Patch' } as const;
  const SIZE_KEYS = Object.keys(SIZES) as (keyof typeof SIZES)[];
</script>

<PRow>
  {#each SIZE_KEYS as s (s)}
    <Chip selected={d.tool === 'spot' && d.spot === s} testId="tool-spot-{s}"
      onclick={() => ((d.tool = 'spot'), (d.spot = s), (d.turning = false))}>{SIZES[s]} · {SPOT_MM[s]} mm</Chip>
  {/each}
  <Chip selected={d.tool === 'brush'} testId="tool-brush" onclick={() => ((d.tool = 'brush'), (d.turning = false))}>Brush</Chip>
</PRow>
<div class="mt-3"><Swatches value={d.paintColour} options={FUR} perRow={FUR_ROW} testId="paint" onpick={(hex) => (d.paintColour = hex)} /></div>
<div class="mt-3 flex flex-wrap items-center gap-2">
  <Chip selected={d.symmetry} testId="symmetry" onclick={() => (d.symmetry = !d.symmetry)}>Mirror both sides</Chip>
  <Chip selected={d.turning} testId="turn" onclick={() => (d.turning = !d.turning)}>✋ Drag to turn</Chip>
  <Chip testId="undo" onclick={() => d.undo()}>↶ Undo</Chip>
  <span class="text-base text-muted md:text-lg" data-testid="stamp-count">{count}/{MAX_STAMPS} dabs</span>
</div>
<p class="mt-2 text-base text-muted md:text-lg">Tap the figure to add a spot, or drag with the brush. The arrows on the figure turn it, to paint its sides and back.</p>
