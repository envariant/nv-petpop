<script lang="ts">
  import { label } from '@petpop/core';
  import { Chip, PRow } from '@petpop/ui-svelte';
  import { useSession } from '../../stores/session.svelte';
  import { useHighlight, useValue } from './vocab';
  let { path, values }: { path: string; values: string[] } = $props();
  const s = useSession();
  const hl = useHighlight();
  const value = useValue();
</script>

<PRow>
  {#each values as v (v)}
    <Chip testId="chip-{path}-{v}" selected={value(path) === v} highlight={value(path) === v && hl(path)} onclick={() => s.tap(path, v)}>
      {label(v)}
    </Chip>
  {/each}
</PRow>
