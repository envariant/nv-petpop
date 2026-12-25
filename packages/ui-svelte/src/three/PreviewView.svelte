<script lang="ts">
  // The Studio's live Build preview: the species base mesh with the spec's morph weights and its painted albedo
  // (masks and palette, packages/scene albedo.ts), re-applied on every tap.
  import { onDestroy, onMount, untrack } from 'svelte';
  import * as THREE from 'three';
  import { assetUrl, type PetSpec } from '@petpop/core';
  import { FigureStage, loadGlb, loadMasks, morphWeights, paintAlbedo, webglAvailable, type Masks } from '@petpop/scene';
  let { spec, spin = true, testId = 'live-preview' }: { spec: PetSpec; spin?: boolean; testId?: string } = $props();
  let el: HTMLDivElement | undefined = $state();
  let failed = $state(!webglAvailable());
  let stage: FigureStage | null = $state.raw(null);
  let model: THREE.Object3D | null = null;
  let masks: Masks | null = null;
  let species = '';
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 256;
  const texture = new THREE.CanvasTexture(canvas);
  texture.flipY = false;
  texture.colorSpace = THREE.SRGBColorSpace;
  const material = new THREE.MeshStandardMaterial({ map: texture, roughness: 0.55, metalness: 0 });

  function apply(sp: PetSpec) {
    if (model) {
      const w = morphWeights(sp);
      model.traverse((o) => {
        const mesh = o as THREE.Mesh;
        if (!mesh.isMesh || !mesh.morphTargetDictionary || !mesh.morphTargetInfluences) return;
        for (const [name, idx] of Object.entries(mesh.morphTargetDictionary)) mesh.morphTargetInfluences[idx] = w[name] ?? 0;
      });
    }
    if (masks) {
      const g = canvas.getContext('2d')!;
      const img = g.createImageData(masks.size, masks.size);
      paintAlbedo(sp, masks, img);
      g.putImageData(img, 0, 0);
      texture.needsUpdate = true;
    }
  }

  async function load(sp: string, s: FigureStage) {
    species = sp;
    try {
      const [obj, m] = await Promise.all([loadGlb(assetUrl(`assets/base/${sp}/base.glb`)), loadMasks(sp).catch(() => null)]);
      if (sp !== species || stage !== s) return;
      obj.traverse((o) => {
        const mesh = o as THREE.Mesh;
        if (mesh.isMesh) mesh.material = material;
      });
      model = obj;
      masks = m;
      apply(untrack(() => $state.snapshot(spec) as PetSpec));
      s.setObject(obj);
    } catch {
      failed = true;
    }
  }

  onMount(() => {
    if (failed || !el) return;
    try {
      stage = new FigureStage(el, { spin, spinSpeed: 0.25 });
    } catch {
      failed = true;
    }
  });
  $effect(() => {
    const sp = spec.species;
    const s = stage;
    if (s && sp !== species) untrack(() => void load(sp, s));
  });
  $effect(() => {
    const sp = $state.snapshot(spec) as PetSpec;
    untrack(() => apply(sp));
  });
  onDestroy(() => {
    species = '';
    stage?.dispose();
    stage = null;
    texture.dispose();
    material.dispose();
  });
</script>

<div class="h-full w-full" data-testid={testId}>
  {#if failed}
    <div class="flex h-full items-center justify-center text-lg text-muted">3D preview unavailable</div>
  {:else}
    <div bind:this={el} class="h-full w-full"></div>
  {/if}
</div>
