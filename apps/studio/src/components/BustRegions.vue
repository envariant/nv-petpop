<script setup lang="ts">
// A bust's colour regions (decisions 151, 152): each mask on the head's template, what it paints and in which colour,
// its PNG (white where the region is), and replace, add or remove. Masks are drawn on the head's own UVs, as
// scripts/derive_head_regions.py writes them (var/imports/dog-heads/regions/masks/). The eye and nose colours here
// only preview: the customer picks them. Any other mask is a marking the customer may switch on: a head's artwork
// options (brows, ears, eye patches, muzzle, crest, blaze; decision 194) each have their own colour, set here as the
// kit's default; "Show" puts one on the bust for review without switching it on in the kit. An artwork drawn on the
// head's vector map (decision 196) has a size too, the kit's default, which the customer's slider starts from.
import { computed } from 'vue';
import { useParts } from '../stores/parts';
const ps = useParts();
const REGIONS = [
  { name: 'markings', label: 'Markings', paints: 'Markings colour (B)' },
  { name: 'markings_c', label: 'Third colour', paints: 'Third colour (C)' },
  { name: 'eye', label: 'Eyes', paints: "the customer's eye colour" },
  { name: 'nose', label: 'Nose', paints: "the customer's nose colour" },
] as const;
const urls = computed(() => (ps.headLayout && ps.kit?.mask_urls?.[ps.headLayout]) || {});
const others = computed(() => Object.keys(urls.value).filter((n) => !REGIONS.some((r) => r.name === n)));
const own = (name: string) => ps.kit?.texture?.colours?.[name] ?? null;
const paints = (name: string, fallback: string) => (own(name) ? 'its own colour' : fallback);
function setOwn(name: string, hex: string) {
  const t = ps.kit?.texture;
  if (t) void ps.setTexture({ ...t, colours: { ...(t.colours ?? {}), [name]: { name: null, hex: hex.toUpperCase() } } });
}
const artwork = (name: string) => (ps.headLayout && ps.kit?.map_urls?.[ps.headLayout]
  ? (ps.kit?.artworks ?? []).find((a) => a.name === name) as { size?: { default?: number } } | undefined : undefined);
const sizeOf = (name: string) => ps.kit?.texture?.sizes?.[name] ?? artwork(name)?.size?.default ?? 0.5;
function setSize(name: string, size: number) {
  const t = ps.kit?.texture;
  if (t) void ps.setTexture({ ...t, sizes: { ...(t.sizes ?? {}), [name]: Math.round(size * 100) / 100 } });
}
function show(name: string, on: boolean) {
  ps.bustShow = on ? [...new Set([...ps.bustShow, name])] : ps.bustShow.filter((n) => n !== name);
}
const swatch = (name: string) => {
  const t = ps.kit?.texture;
  if (own(name)) return own(name)!.hex;
  if (name === 'markings') return (t?.secondary ?? t?.base)?.hex;
  if (name === 'markings_c') return (t?.tertiary ?? t?.secondary ?? t?.base)?.hex;
  if (name === 'eye') return ps.bustEye;
  if (name === 'nose') return ps.bustNose;
  return null;
};
function picked(name: string, e: Event) {
  const input = e.target as HTMLInputElement;
  const f = input.files?.[0];
  if (f) void ps.putMask(name, f);
  input.value = '';
}
</script>

<template>
  <div data-testid="bust-regions">
    <p class="mb-2 text-sm text-muted">
      Masks on <code>{{ ps.headLayout }}</code>: a PNG on the head's UVs, white where the region is. Everything else is the coat (A).
    </p>
    <div v-for="r in [...REGIONS, ...others.map((n) => ({ name: n, label: n.replace(/_/g, ' '), paints: paints(n, 'colour B') }))]" :key="r.name"
      class="mb-2 flex items-center gap-3 rounded-tile bg-card p-2 shadow-soft" :data-testid="`region-${r.name}`" :data-present="urls[r.name] ? 'true' : 'false'">
      <img v-if="urls[r.name]" :src="urls[r.name]" alt="" class="h-14 w-14 shrink-0 rounded border-2 border-line bg-black object-contain" :data-testid="`region-${r.name}-mask`" />
      <div v-else class="flex h-14 w-14 shrink-0 items-center justify-center rounded border-2 border-dashed border-line text-xs text-muted">none</div>
      <div class="min-w-0 flex-1 text-sm">
        <div class="flex items-center gap-2 font-semibold">
          {{ r.label }}
          <span v-if="urls[r.name] && swatch(r.name)" class="inline-block h-4 w-4 rounded-full border border-line" :style="{ background: swatch(r.name)! }" />
        </div>
        <div class="text-muted">{{ urls[r.name] ? `painted in ${r.paints}` : 'not detected: painted as the coat' }}</div>
      </div>
      <input v-if="urls[r.name] && artwork(r.name)" type="range" min="0" max="1" step="0.01" :value="sizeOf(r.name)" class="w-24"
        :aria-label="`${r.label} default size`" :data-testid="`region-${r.name}-size`" @change="setSize(r.name, Number(($event.target as HTMLInputElement).value))" />
      <template v-if="urls[r.name] && own(r.name)">
        <input type="color" :value="own(r.name)!.hex" class="h-8 w-10 cursor-pointer rounded border-2 border-line bg-paper" :data-testid="`region-${r.name}-colour`"
          @change="setOwn(r.name, ($event.target as HTMLInputElement).value)" />
        <label class="flex items-center gap-1 text-sm">
          <input type="checkbox" :checked="ps.bustShow.includes(r.name)" :data-testid="`region-${r.name}-show`" @change="show(r.name, ($event.target as HTMLInputElement).checked)" />Show
        </label>
      </template>
      <label class="cursor-pointer text-sm underline">
        {{ urls[r.name] ? 'Replace' : 'Add' }}
        <input type="file" accept=".png,image/png" class="hidden" :data-testid="`region-${r.name}-upload`" @change="picked(r.name, $event)" />
      </label>
      <button v-if="urls[r.name]" class="text-sm underline" :data-testid="`region-${r.name}-remove`" @click="ps.removeMask(r.name)">Remove</button>
    </div>
    <div class="mt-3 flex flex-wrap items-center gap-4 text-sm">
      <label class="flex items-center gap-2">Preview eyes
        <input v-model="ps.bustEye" type="color" class="h-8 w-10 cursor-pointer rounded border-2 border-line bg-paper" data-testid="bust-eye-preview" />
      </label>
      <label class="flex items-center gap-2">Preview nose
        <input v-model="ps.bustNose" type="color" class="h-8 w-10 cursor-pointer rounded border-2 border-line bg-paper" data-testid="bust-nose-preview" />
      </label>
    </div>
  </div>
</template>
