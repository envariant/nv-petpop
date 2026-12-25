<script lang="ts">
  import { Chip, PRow } from '@petpop/ui-svelte';
  import { useSession } from '../../stores/session.svelte';
  import { MARK_LABEL, useHighlight } from './vocab';
  const s = useSession();
  const hl = useHighlight();
  const marks = $derived<string[]>((s.spec?.colour.markings ?? []) as string[]);
  const toggle = (m: string) => s.tap('colour.markings', marks.includes(m) ? marks.filter((x) => x !== m) : [...marks, m]);
</script>

<div class="mt-3">
  <PRow>
    {#each Object.entries(MARK_LABEL) as [m, title] (m)}
      <Chip testId="chip-marking-{m}" selected={marks.includes(m)} highlight={marks.includes(m) && hl('colour.markings')} onclick={() => toggle(m)}>
        {title}
      </Chip>
    {/each}
  </PRow>
</div>
