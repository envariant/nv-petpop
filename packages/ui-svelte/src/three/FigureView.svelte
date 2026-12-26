<script lang="ts">
  // A library composition on a FigureStage (the Design screen): geometry, shells and colours from the composition,
  // tap or drag to paint when `paint` is on (orbit otherwise), and the atlas bake for gate 7 (print = screen).
  // `lib` is used as given: keep it out of deep state ($state.raw) in the caller.
  import { onDestroy, onMount, untrack } from 'svelte';
  import TurnButtons from './TurnButtons.svelte';
  import { ComposedFigure, FigureStage, webglAvailable, type Composition, type LoadedLibrary, type PaintHit } from '@petpop/scene';
  let { lib, composition, paint = false, spin = false, interactive = true, testId = 'design-preview', onBake, onpaint }:
    { lib: LoadedLibrary; composition: Composition; paint?: boolean; spin?: boolean; interactive?: boolean; testId?: string;
      onBake?: (bake: () => Uint8Array) => void; onpaint?: (hit: PaintHit) => void } = $props();
  let el: HTMLDivElement | undefined = $state();
  let failed = $state(!webglAvailable());
  let stage: FigureStage | null = $state.raw(null);
  let figure: ComposedFigure | null = null;
  let painting = false;
  /** A plain copy of the (reactive, JSON) composition for three.js; reading it all also makes an effect track it all. */
  const plain = (c: Composition): Composition => $state.snapshot(c) as Composition;

  async function build(l: LoadedLibrary, s: FigureStage) {
    const mine = new ComposedFigure(l);
    figure = mine;
    await mine.update(untrack(() => plain(composition)));
    if (figure !== mine || stage !== s) return;
    s.setObject(mine.root);
    untrack(() => onBake)?.(() => mine.bake(s.renderer));
  }
  async function apply(c: Composition) {
    const f = figure;
    if (!f || !stage) return;
    if (await f.update(c)) stage.fit();
  }
  function hit(e: PointerEvent, dragging: boolean) {
    if (!paint || !stage || !figure) return;
    const p = figure.pick(stage.rayFrom(e));
    if (p) onpaint?.({ p, dragging });
  }
  function down(e: PointerEvent) {
    painting = true;
    hit(e, false);
  }
  function move(e: PointerEvent) {
    if (painting) hit(e, true);
  }
  function up() {
    painting = false;
  }
  onMount(() => {
    if (failed || !el) return;
    try {
      stage = new FigureStage(el, { spin, interactive: interactive && !paint });
    } catch {
      failed = true;
    }
  });
  $effect(() => {
    if (stage) void build(lib, stage);
  });
  $effect(() => {
    const c = plain(composition);
    untrack(() => void apply(c));
  });
  $effect(() => {
    const on = interactive && !paint;
    stage?.setInteractive(on);
  });
  $effect(() => {
    const s = spin;
    if (stage) stage.spin = s;
  });
  onDestroy(() => {
    figure = null;
    stage?.dispose();
    stage = null;
  });
</script>

<div data-testid={testId} role="application" class="relative h-full w-full" style:touch-action={paint || interactive ? 'none' : 'auto'}
  onpointerdown={down} onpointermove={move} onpointerup={up} onpointerleave={up}>
  {#if failed}
    <div class="flex h-full items-center justify-center text-lg text-muted">3D preview unavailable</div>
  {:else}
    <div bind:this={el} class="h-full w-full"></div>
    {#if paint}<TurnButtons onturn={(r) => stage?.turn(r)} />{/if}
  {/if}
</div>
