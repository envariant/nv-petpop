<script lang="ts">
  import { assetUrl, label } from '@petpop/core';
  import { Tile } from '@petpop/ui-svelte';
  import { useSession } from '../../stores/session.svelte';
  import { TILE_LABEL, useHighlight, useValue } from './vocab';
  let { path, values }: { path: string; values: string[] } = $props();
  const s = useSession();
  const hl = useHighlight();
  const value = useValue();
</script>

<div class="grid grid-cols-[repeat(auto-fill,minmax(7rem,1fr))] gap-3">
  {#each values as v (v)}
    <Tile label={label(TILE_LABEL[v] ?? v)} selected={value(path) === v} highlight={value(path) === v && hl(path)}
      testId="tile-{path}-{v}" onclick={() => s.tap(path, v)}>
      <img src={assetUrl(`assets/tiles/${s.spec!.species}/${path}__${v}.png`)} alt="" class="h-20 w-20 object-contain" draggable="false" />
    </Tile>
  {/each}
</div>
