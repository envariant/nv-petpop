<script lang="ts">
  // A figure of part kits on a FigureStage: the parts placed and painted from the composition,
  // extras on its sockets, refit when they move; orbit when interactive, tap or drag to paint when `paint` is on.
  // data-ready, data-shape and data-extras let tests see it built, re-placed and dressed.
  // `manifest` and `kit` are used as given: keep them out of deep state ($state.raw) in the caller.
  import { onDestroy, onMount, untrack } from 'svelte';
  import TurnButtons from './TurnButtons.svelte';
  import { FigureStage, KitFigure, webglAvailable, type Kit, type KitComposition, type KitHit, type KitManifest } from '@petpop/scene';
  let { manifest, kit, composition, url, spin = false, interactive = true, paint = false, testId = 'design-preview', onBake, onpaint }:
    { manifest: KitManifest; kit: Kit; composition: KitComposition; url: (path: string) => string;
      spin?: boolean; interactive?: boolean; paint?: boolean; testId?: string;
      onBake?: (bake: (size: number) => Promise<Record<string, { key: string; rgba: Uint8Array }>>) => void;
      onpaint?: (hit: KitHit & { dragging: boolean }) => void } = $props();
  let el: HTMLDivElement | undefined = $state();
  let failed = $state(!webglAvailable());
  let ready = $state(false);
  let shape = $state('');
  let extras = $state('');
  let stage: FigureStage | null = $state.raw(null);
  let painting = false;
  let figure: KitFigure | null = null;
  /** A plain copy for three.js; reading it all also makes an effect track it all. */
  const plain = (c: KitComposition): KitComposition => $state.snapshot(c) as KitComposition;
  const shapeOf = (c: KitComposition) => JSON.stringify([c.variants, c.preset_id, c.pose_id]);

  async function build(m: KitManifest, k: Kit, s: FigureStage) {
    figure?.dispose();
    const mine = new KitFigure(m, k, untrack(() => url));
    figure = mine;
    const c = untrack(() => plain(composition));
    await mine.update(c);
    if (figure !== mine || stage !== s) return;
    s.setObject(mine.root);
    ready = true;
    shape = shapeOf(c);
    extras = mine.extraIds().join(',');
    untrack(() => onBake)?.((size) => mine.bakeTiles(untrack(() => plain(composition)), size));
  }
  async function apply(c: KitComposition) {
    const f = figure;
    if (!f || !stage || !ready) return;
    if (await f.update(c)) stage.fit();
    shape = shapeOf(c);
    extras = f.extraIds().join(',');
  }
  function hit(e: PointerEvent, dragging: boolean) {
    if (!paint || !stage || !figure) return;
    const h = figure.pick(stage.rayFrom(e));
    if (h) onpaint?.({ ...h, dragging });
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
    const [m, k, s] = [manifest, kit, stage];
    if (!s) return;
    untrack(() => {
      ready = false;
      void build(m, k, s);
    });
  });
  $effect(() => {
    const c = plain(composition);
    untrack(() => void apply(c));
  });
  $effect(() => {
    const s = spin;
    if (stage) stage.spin = s;
  });
  $effect(() => {
    const on = interactive && !paint;
    stage?.setInteractive(on);
  });
  onDestroy(() => {
    figure?.dispose();
    figure = null;
    stage?.dispose();
    stage = null;
  });
</script>

<div data-testid={testId} role="application" data-ready={ready ? 'true' : 'false'} data-shape={shape} data-extras={extras} class="relative h-full w-full"
  style:touch-action={interactive ? 'none' : 'auto'} onpointerdown={down} onpointermove={move} onpointerup={up} onpointercancel={up} onpointerleave={up}>
  {#if failed}
    <div class="flex h-full items-center justify-center text-lg text-muted">3D preview unavailable</div>
  {:else}
    <div bind:this={el} class="h-full w-full"></div>
    {#if paint}<TurnButtons onturn={(r) => stage?.turn(r)} />{/if}
  {/if}
</div>
