<script setup lang="ts">
// A head-only kit as a bust: the head painted with its colour regions the way the kiosk paints it
// (@petpop/scene's KitFigure over the kit's masks, its artworks drawn on the head's vector map at their sizes, decision
// 196), or, with `original`, in the head's own generated texture. The figure is rebuilt only when the head, a mask or
// the map changes; a colour or a size repaints it.
import { computed } from 'vue';
import { GlbView, KitFigureView } from '@petpop/ui-vue';
import { ownColours, startingKitComposition, type Artwork, type Kit, type KitComposition, type KitEyes, type KitManifest, type KitTexture } from '@petpop/scene';
import { useParts } from '../stores/parts';
const ps = useParts();
const head = computed(() => {
  const parts = ps.kit?.parts.filter((p) => p.kind === 'head') ?? [];
  return parts.find((p) => p.variant === ps.kit?.defaults.head) ?? parts[0] ?? null;
});
let last: { key: string; kit: Kit; manifest: KitManifest } | null = null;
/** The kit and its masks as a release would carry them; the files are Studio's own signed URLs. */
const built = computed(() => {
  const k = ps.kit;
  const h = head.value;
  if (!k || !h) return null;
  const urls = (h.uv_layout && k.mask_urls?.[h.uv_layout]) || {};
  const masks = Object.entries(urls).map(([name, file]) => ({ uv_layout: h.uv_layout!, name, file }));
  const mapUrl = h.uv_layout ? k.map_urls?.[h.uv_layout] : undefined;
  const maps = mapUrl ? [{ uv_layout: h.uv_layout!, file: mapUrl }] : [];
  // signed URLs change on every fetch: the part's hash and each mask's and the map's version say whether anything changed
  const key = JSON.stringify([h.part_id, h.sha256, h.stretch, h.eyes ?? null, masks.map((x) => [x.name, x.file.split('&v=')[1] ?? x.file]),
    mapUrl?.split('&v=')[1] ?? mapUrl ?? null, (k.artworks ?? []).length]);
  if (last?.key === key) return last;
  const kit: Kit = {
    kit_version: 'kit-4', scope: 'head', species: k.species, breed_id: k.breed_id, label: k.breed_label, version: k.version,
    parts: [{ part_id: h.part_id, kind: 'head', variant: h.variant, label: h.label, mesh: { file: h.mesh_url, sha256: h.sha256, tris: h.tris },
      uv_layout: h.uv_layout ?? undefined, stretch: (h.stretch ?? [1, 1, 1]) as [number, number, number],
      eyes: (h.eyes ?? undefined) as KitEyes | undefined }],
    defaults: { head: h.variant } as Kit['defaults'], poses: [], default_pose: k.default_pose, texture: null,
  };
  last = { key, kit, manifest: { release_version: 'studio', species: k.species, kits: [kit], masks, maps,
    artworks: maps.length ? (k.artworks ?? []) as unknown as Artwork[] : [] } };
  return last;
});
const composition = computed<KitComposition | null>(() => {
  const b = built.value;
  const t = ps.kit?.texture;
  if (!b) return null;
  const c = startingKitComposition(b.manifest, b.kit);
  if (t) c.texture = { base: { ...t.base }, secondary: t.secondary ? { ...t.secondary } : null, tertiary: t.tertiary ? { ...t.tertiary } : null,
    pattern: t.pattern ?? null, markings: [...new Set([...(t.markings ?? []), ...ps.bustShow])], ...ownColours(t as KitTexture) };
  return { ...c, eye_colour: ps.bustEye, nose_colour: ps.bustNose };
});
</script>

<template>
  <div class="h-full w-full" data-testid="bust-stage">
    <GlbView v-if="ps.bustOriginal && head" :key="head.part_id" :url="head.mesh_url" :spin="false" interactive test-id="bust-original" />
    <KitFigureView v-else-if="built && composition" :manifest="built.manifest" :kit="built.kit" :composition="composition" :url="(p) => p"
      test-id="bust-view" />
    <div v-else class="flex h-full items-center justify-center text-lg text-muted">This kit has no head yet.</div>
  </div>
</template>
