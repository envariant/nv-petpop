<script setup lang="ts">
// Markings for a figure of part kits (decision 136): the coat (colour A), the markings' colour (B) and a third (C) for
// tricolour patterns, which markings are on (those the breed's parts have masks for), and the eyes and nose when
// the head has masks for them. A marking with a colour of its own (a head's artwork options: brows, ears, eye
// patches, muzzle, crest, blaze; decision 194) gets its own colour row while it is on; the rest share colour B. An
// artwork the release can draw on the head (decision 196) gets a size slider too, drawn here as it prints. A breed with
// a coat of its own (decision 197) has its layers (Coat 2 to 4, each its own colour row) and a switch per region its
// coat draws (the breed's ears, muzzle, ...), on by default; switched off, the region shows the coat beneath.
// Painted on screen as in print. A bust (decision 150) is designed here alone.
import { computed } from 'vue';
import { label } from '@petpop/core';
import { COAT, EYE, NOSE, OWN, artworkOf, defaultSize, isSwitch, markingsOf } from '@petpop/scene';
import { Chip, PRow, PSection } from '@petpop/ui-vue';
import { useDesign } from '../../stores/design';
import Swatches from './Swatches.vue';
import { EYES, FUR, FUR_ROW, NOSES } from './palettes';
const d = useDesign();
const c = computed(() => d.kitComposition!);
const masks = computed(() => (d.kitManifest().masks ?? []).filter((m) => d.kit!.parts.some((p) => p.uv_layout === m.uv_layout)).map((m) => m.name));
// the pattern's mask (a bust's detected `markings` region, decision 151) is always on: its colour is the choice
const markings = computed(() => [...new Set([...markingsOf(d.kitManifest(), d.kit!), ...c.value.texture.markings])].filter((m) => m !== c.value.texture.pattern));
const own = computed(() => c.value.texture.colours ?? {});
// markings on that have their own colour, each with a row; colour B is offered while anything else uses it
// on the head's template, the artworks the release can draw at a size (its map and the artwork)
const headLayout = computed(() => d.kit!.parts.find((p) => p.kind === 'head')?.uv_layout ?? null);
const artOf = (m: string) => (headLayout.value ? artworkOf(d.kitManifest(), headLayout.value, m)?.art ?? null : null);
// the breed's coat layers and switches are drawn from the head's map itself
const hasMap = computed(() => !!headLayout.value && !!d.kitManifest().maps?.some((x) => x.uv_layout === headLayout.value));
const sized = (m: string) => !!artOf(m) || (hasMap.value && (COAT.includes(m) || isSwitch(m)));
const sizeOf = (m: string) => c.value.texture.sizes?.[m] ?? (artOf(m) ? defaultSize(artOf(m)!) : 0.5);
const rows = computed(() => c.value.texture.markings.filter((m) => own.value[m] || sized(m)));
const usesB = computed(() => !!c.value.texture.pattern || markings.value.some((m) => !own.value[m] && !isSwitch(m)));
const markingLabel = (m: string) => (COAT.includes(m) ? `Coat ${COAT.indexOf(m) + 2}` : isSwitch(m) ? `Breed's ${label(m.slice(OWN.length)).toLowerCase()}` : label(m));
const nameOf = (hex: string) => FUR.find((f) => f.hex.toUpperCase() === hex.toUpperCase())?.name ?? null;
</script>

<template>
  <PSection title="Coat" test-id="kit-coat">
    <Swatches :value="c.texture.base.hex" :options="FUR" :per-row="FUR_ROW" test-id="kit-coat" @pick="(hex) => d.setKitColour('base', hex, nameOf(hex) ?? undefined)" />
  </PSection>
  <PSection v-if="markings.length" title="Markings" test-id="kit-markings">
    <PRow>
      <Chip v-for="m in markings" :key="m" :selected="c.texture.markings.includes(m)" :test-id="`kit-marking-${m}`" @click="d.toggleMarking(m)">{{ markingLabel(m) }}</Chip>
    </PRow>
  </PSection>
  <PSection v-for="m in rows" :key="`own-${m}`" :title="own[m] ? `${markingLabel(m)} colour` : markingLabel(m)" :test-id="`kit-colour-${m}`">
    <div v-if="sized(m)" class="mb-2 flex items-center gap-3">
      <span class="w-16 font-display text-lg">Size</span>
      <input type="range" min="0" max="1" step="0.01" :value="sizeOf(m)" class="h-10 flex-1 accent-[rgb(var(--pp-accent))]"
        :aria-label="`${markingLabel(m)} size`" :data-testid="`kit-size-${m}`" @input="d.setArtworkSize(m, Number(($event.target as HTMLInputElement).value))" />
    </div>
    <Swatches v-if="own[m]" :value="own[m].hex" :options="FUR" :per-row="FUR_ROW" :test-id="`kit-colour-${m}`" @pick="(hex) => d.setMarkingColour(m, hex, nameOf(hex) ?? undefined)" />
  </PSection>
  <PSection v-if="usesB" title="Markings colour" test-id="kit-secondary">
    <Swatches :value="(c.texture.secondary ?? c.texture.base).hex" :options="FUR" :per-row="FUR_ROW" test-id="kit-secondary" @pick="(hex) => d.setKitColour('secondary', hex, nameOf(hex) ?? undefined)" />
  </PSection>
  <PSection v-if="c.texture.tertiary" title="Third colour" test-id="kit-tertiary">
    <Swatches :value="c.texture.tertiary.hex" :options="FUR" :per-row="FUR_ROW" test-id="kit-tertiary" @pick="(hex) => d.setKitColour('tertiary', hex, nameOf(hex) ?? undefined)" />
  </PSection>
  <PSection v-if="masks.includes(EYE)" title="Eyes" test-id="kit-eyes">
    <Swatches :value="c.eye_colour ?? ''" :options="EYES" test-id="kit-eyes" @pick="d.setEyes" />
  </PSection>
  <PSection v-if="masks.includes(NOSE)" title="Nose" test-id="kit-nose">
    <Swatches :value="c.nose_colour ?? ''" :options="NOSES" test-id="kit-nose" @pick="d.setNose" />
  </PSection>
</template>
