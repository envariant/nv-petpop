<script lang="ts">
  import { Chip, PRow } from '@petpop/ui-svelte';
  import { useCurate } from '../stores/curate.svelte';
  const c = useCurate();
  const SPECIES = ['dog', 'cat'] as const;
</script>

<PRow>
  {#each SPECIES as sp (sp)}
    <Chip selected={c.species === sp} testId="curate-species-{sp}" onclick={() => c.species !== sp && c.guard(() => c.setSpecies(sp))}>
      {sp === 'dog' ? 'Dogs' : 'Cats'}
    </Chip>
  {/each}
</PRow>
