<script lang="ts">
  import { PSection, Tile } from '@petpop/ui-svelte';
  import { useDesign } from '../../stores/design.svelte';
  import Swatches from './Swatches.svelte';
  import { EYES, NOSES, SHELL_COLOURS } from './palettes';
  const d = useDesign();
  // either figure: a whole-figure composition or a figure of parts
  const c = $derived({ shells: d.active?.shells ?? [], eye_colour: d.active?.eye_colour ?? '#3B2412', nose_colour: d.active?.nose_colour ?? '#1E1B1A' });
</script>

<PSection title="Accessories">
  <div class="grid grid-cols-[repeat(auto-fill,minmax(5.5rem,1fr))] gap-2">
    {#each d.manifest().shell_parts as s (s.id)}
      <Tile label={s.name} selected={c.shells.some((x) => x.part_id === s.id)} testId="shell-{s.id}" onclick={() => d.toggleShell(s.id)}>
        <img src={d.fileUrl(s.thumbnail)} alt="" class="h-14 w-14 object-contain" draggable="false" />
      </Tile>
    {/each}
  </div>
  {#each c.shells as s (s.part_id)}
    <div class="mt-3">
      <Swatches value={s.colour} options={SHELL_COLOURS} testId="shell-colour-{s.part_id}" size="2.25rem" onpick={(hex) => d.setShellColour(s.part_id, hex)} />
    </div>
  {/each}
</PSection>
<PSection title="Eyes" testId="eyes"><Swatches value={c.eye_colour} options={EYES} testId="eye" onpick={d.setEyes} /></PSection>
<PSection title="Nose" testId="nose"><Swatches value={c.nose_colour} options={NOSES} testId="nose" onpick={d.setNose} /></PSection>
