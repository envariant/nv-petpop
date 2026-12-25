<script lang="ts">
  // A GLB figure on a FigureStage (the attract loop, the result and order screens), with an image fallback when WebGL
  // or the model is unavailable.
  import { onDestroy, onMount } from 'svelte';
  import { FigureStage, loadGlb, setClay, webglAvailable } from '@petpop/scene';
  import type { Object3D } from 'three';
  let { url, spin = true, interactive = false, clay = false, fallbackImage, testId }:
    { url: string; spin?: boolean; interactive?: boolean; clay?: boolean; fallbackImage?: string; testId?: string } = $props();
  let el: HTMLDivElement | undefined = $state();
  let failed = $state(!webglAvailable());
  let stage: FigureStage | null = $state.raw(null);
  let model: Object3D | null = null;
  let seq = 0;
  async function load(u: string, s: FigureStage) {
    const mine = ++seq;
    try {
      const obj = await loadGlb(u);
      if (mine !== seq || stage !== s) return;
      model = obj;
      setClay(obj, clay);
      s.setObject(obj);
    } catch {
      failed = true;
    }
  }
  onMount(() => {
    if (failed || !el) return;
    try {
      stage = new FigureStage(el, { spin, interactive });
    } catch {
      failed = true;
    }
  });
  // the stage is set once, so this runs when it appears and whenever the url changes
  $effect(() => {
    if (stage) void load(url, stage);
  });
  $effect(() => {
    const c = clay;
    if (model) setClay(model, c);
  });
  $effect(() => {
    const s = spin;
    if (stage) stage.spin = s;
  });
  onDestroy(() => {
    seq++;
    stage?.dispose();
    stage = null;
  });
</script>

<div class="h-full w-full" data-testid={testId}>
  {#if failed && fallbackImage}
    <img src={fallbackImage} alt="figurine" class="h-full w-full object-contain" />
  {:else if failed}
    <div class="flex h-full items-center justify-center text-lg text-muted">3D preview unavailable</div>
  {:else}
    <div bind:this={el} class="h-full w-full"></div>
  {/if}
</div>
