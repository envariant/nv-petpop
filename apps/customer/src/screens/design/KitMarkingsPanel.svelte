<script lang="ts">
  // Markings for a figure of part kits: the coat (colour A), the markings' colour (B) and a third (C) for
  // tricolour patterns, which markings are on (those the breed's parts have masks for), and the eyes and nose when
  // the head has masks for them. A marking with a colour of its own (a head's artwork options: brows, ears, eye
  // patches, muzzle, crest, blaze) gets its own colour row while it is on; the rest share colour B. An
  // artwork the release can draw on the head gets a size slider too, drawn here as it prints. A breed with
  // a coat of its own has its layers (Coat 2 to 4, each its own colour row) and a switch per region its
  // coat draws (the breed's ears, muzzle, ...), on by default; switched off, the region shows the coat beneath.
  // Painted on screen as in print. A bust is designed here alone.
  import { label } from '@petpop/core';
  import { COAT, EYE, NOSE, OWN, artworkOf, defaultSize, isSwitch, markingsOf } from '@petpop/scene';
  import { Chip, PRow, PSection } from '@petpop/ui-svelte';
  import { useDesign } from '../../stores/design.svelte';
  import ColourToggle from './ColourToggle.svelte';
  import Swatches from './Swatches.svelte';
  import { EYES, FUR, FUR_ROW, NOSES } from './palettes';
  const d = useDesign();
  const c = $derived(d.kitComposition!);
  const masks = $derived((d.kitManifest().masks ?? []).filter((m) => d.kit!.parts.some((p) => p.uv_layout === m.uv_layout)).map((m) => m.name));
  // the pattern's mask (a bust's detected `markings` region) is always on: its colour is the choice
  const markings = $derived([...new Set([...markingsOf(d.kitManifest(), d.kit!), ...c.texture.markings])].filter((m) => m !== c.texture.pattern));
  const own = $derived(c.texture.colours ?? {});
  // markings on that have their own colour, each with a row; colour B is offered while anything else uses it
  // on the head's template, the artworks the release can draw at a size (its map and the artwork)
  const headLayout = $derived(d.kit!.parts.find((p) => p.kind === 'head')?.uv_layout ?? null);
  const artOf = (m: string) => (headLayout ? artworkOf(d.kitManifest(), headLayout, m)?.art ?? null : null);
  // the breed's coat layers and switches are drawn from the head's map itself
  const hasMap = $derived(!!headLayout && !!d.kitManifest().maps?.some((x) => x.uv_layout === headLayout));
  const sized = (m: string) => !!artOf(m) || (hasMap && (COAT.includes(m) || isSwitch(m)));
  const sizeOf = (m: string) => c.texture.sizes?.[m] ?? (artOf(m) ? defaultSize(artOf(m)!) : 0.5);
  const rows = $derived(c.texture.markings.filter((m) => own[m] || sized(m)));
  const usesB = $derived(!!c.texture.pattern || markings.some((m) => !own[m] && !isSwitch(m)));
  const markingLabel = (m: string) => (COAT.includes(m) ? `Coat ${COAT.indexOf(m) + 2}` : isSwitch(m) ? `Breed's ${label(m.slice(OWN.length)).toLowerCase()}` : label(m));
  // one marking shows its colours at a time: the last one switched on, at first the first with a colour of its own
  let picked = $state<string | null>(null);
  const open = $derived(picked ?? rows.find((m) => own[m]) ?? null);
  function toggle(m: string) {
    if (!c.texture.markings.includes(m) && own[m]) picked = m;
    d.toggleMarking(m);
  }
  const nameOf = (hex: string) => FUR.find((f) => f.hex.toUpperCase() === hex.toUpperCase())?.name ?? null;
</script>

<PSection title="Coat" testId="kit-coat">
  <Swatches value={c.texture.base.hex} options={FUR} perRow={FUR_ROW} testId="kit-coat" onpick={(hex) => d.setKitColour('base', hex, nameOf(hex) ?? undefined)} />
</PSection>
{#if markings.length}
  <PSection title="Markings" testId="kit-markings">
    <PRow>
      {#each markings as m (m)}
        <Chip selected={c.texture.markings.includes(m)} testId="kit-marking-{m}" onclick={() => toggle(m)}>{markingLabel(m)}</Chip>
      {/each}
    </PRow>
  </PSection>
{/if}
{#each rows as m (`own-${m}`)}
  <section class="mb-3 rounded-tile bg-card p-3 shadow-soft" data-testid="kit-colour-{m}">
    <div class="flex items-center gap-3">
      <h3 class="w-24 shrink-0 font-display text-base font-semibold leading-tight md:w-28 md:text-lg">{markingLabel(m)}</h3>
      {#if sized(m)}
        <input type="range" min="0" max="1" step="0.01" value={sizeOf(m)} class="h-10 min-w-0 flex-1 accent-[rgb(var(--pp-accent))]"
          aria-label="{markingLabel(m)} size" data-testid="kit-size-{m}" oninput={(e) => d.setArtworkSize(m, Number(e.currentTarget.value))} />
      {:else}<span class="flex-1"></span>{/if}
      {#if own[m]}<ColourToggle hex={own[m].hex} name={markingLabel(m)} open={open === m} testId="kit-colours-{m}" onclick={() => (picked = open === m ? '' : m)} />{/if}
    </div>
    {#if own[m] && open === m}
      <div class="mt-2"><Swatches value={own[m].hex} options={FUR} perRow={FUR_ROW} testId="kit-colour-{m}" onpick={(hex) => d.setMarkingColour(m, hex, nameOf(hex) ?? undefined)} /></div>
    {/if}
  </section>
{/each}
{#if usesB}
  <PSection title="Markings colour" testId="kit-secondary">
    <Swatches value={(c.texture.secondary ?? c.texture.base).hex} options={FUR} perRow={FUR_ROW} testId="kit-secondary" onpick={(hex) => d.setKitColour('secondary', hex, nameOf(hex) ?? undefined)} />
  </PSection>
{/if}
{#if c.texture.tertiary}
  <PSection title="Third colour" testId="kit-tertiary">
    <Swatches value={c.texture.tertiary.hex} options={FUR} perRow={FUR_ROW} testId="kit-tertiary" onpick={(hex) => d.setKitColour('tertiary', hex, nameOf(hex) ?? undefined)} />
  </PSection>
{/if}
{#if masks.includes(EYE)}
  <PSection title="Eyes" testId="kit-eyes">
    <Swatches value={c.eye_colour ?? ''} options={EYES} testId="kit-eyes" onpick={d.setEyes} />
  </PSection>
{/if}
{#if masks.includes(NOSE)}
  <PSection title="Nose" testId="kit-nose">
    <Swatches value={c.nose_colour ?? ''} options={NOSES} testId="kit-nose" onpick={d.setNose} />
  </PSection>
{/if}
