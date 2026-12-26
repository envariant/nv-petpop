<script lang="ts">
  // Design (BRIEF Section 16): the customer assembles the figurine from the library and paints it. Portrait: the
  // preview on top, the tools below; landscape: the preview on the left, the tools in a column on the right. A breed with
  // a part kit in the release is a figure of parts: its own Shape and Markings tabs, and Paint and Extras
  // as for any figure. A bust of a head-only kit has its colours alone: one Colours tab.
  import { untrack } from 'svelte';
  import { FigureView, KitFigureView, PButton, PTitle, ScrollArea, cx, isKiosk } from '@petpop/ui-svelte';
  import { useDesign, type Tab } from '../stores/design.svelte';
  import { useSession } from '../stores/session.svelte';
  import ShapePanel from './design/ShapePanel.svelte';
  import PatternsPanel from './design/PatternsPanel.svelte';
  import PaintPanel from './design/PaintPanel.svelte';
  import ExtrasPanel from './design/ExtrasPanel.svelte';
  import KitShapePanel from './design/KitShapePanel.svelte';
  import KitMarkingsPanel from './design/KitMarkingsPanel.svelte';
  const s = useSession();
  const d = useDesign();
  const TABS: { id: Tab; label: string }[] = [
    { id: 'shape', label: 'Shape' },
    { id: 'patterns', label: 'Markings' },
    { id: 'paint', label: 'Paint' },
    { id: 'extras', label: 'Extras' },
  ];
  const BUST_TABS: { id: Tab; label: string }[] = [{ id: 'patterns', label: 'Colours' }];
  const tabs = $derived(d.bust ? BUST_TABS : TABS);
  const panels = $derived(d.kitMode ? { shape: KitShapePanel, patterns: KitMarkingsPanel, paint: PaintPanel, extras: ExtrasPanel }
    : { shape: ShapePanel, patterns: PatternsPanel, paint: PaintPanel, extras: ExtrasPanel });
  const Panel = $derived(panels[d.tab]);
  // the breed, at once and whenever it changes: begin its design unless this one is it already
  $effect.pre(() => {
    const b = s.breed;
    untrack(() => {
      if (b && (!d.active || d.active.breed_id !== b.id || d.active.species !== b.species)) void d.begin(b);
    });
  });
  const askReset = () => (s.question = {
    title: 'Back to the breed look?', yes: 'Put it back', no: 'Keep my changes', run: () => d.resetLook(s.breed!),
    body: `Your colours, markings, spots and extras go, and the figurine is back to the usual ${s.breed!.short_label}.`,
  });
  let showQuote = $state(false);
  const ready = $derived(d.kitMode ? !!(d.kit && d.kitComposition) : !!(d.lib && d.composition));
  const painting = $derived(d.tab === 'paint' && !d.turning);
  /** Dev and test builds only: gate 7 bakes the on-screen atlas and compares it with the export's (print = screen). */
  const onBake = (bake: () => Uint8Array) => {
    if (import.meta.env.DEV) (window as unknown as { __petpop: unknown }).__petpop = { bake, composition: () => $state.snapshot(d.composition) };
  };
  /** The same for a figure of parts: every slot's tile at a size, as the export paints it (gate 7). */
  const onKitBake = (bake: (size: number) => Promise<Record<string, { key: string; rgba: Uint8Array }>>) => {
    if (import.meta.env.DEV) (window as unknown as { __petpop: unknown }).__petpop = { bakeTiles: bake, composition: () => $state.snapshot(d.kitComposition) };
  };
</script>

{#if !s.breed}
  <div></div>
{:else if d.libError}
  <div class="flex h-full flex-col items-center justify-center gap-4 px-6 text-center" data-testid="design-error">
    <PTitle sub="Please ask a member of staff.">{d.libError}</PTitle>
  </div>
{:else}
  <div class="flex h-full flex-col gap-3 px-4 pb-4 pt-2 md:px-8 landscape:md:flex-row landscape:md:gap-6" data-testid="design">
    <div class={cx('relative order-2 min-h-[14rem] shrink-0 overflow-hidden rounded-tile bg-card shadow-soft landscape:md:order-1 landscape:md:h-full landscape:md:flex-1', isKiosk ? 'h-[42%]' : 'h-[36%] sm:h-[42%]', painting && 'ring-highlight')}>
      {#if ready && d.kitMode}
        <KitFigureView manifest={d.kitManifest()} kit={d.kit!} composition={d.kitComposition!} url={d.fileUrl} paint={painting} onBake={onKitBake} onpaint={d.paint} />
      {:else if ready}
        <FigureView lib={d.lib!} composition={d.composition!} paint={painting} {onBake} onpaint={d.paint} />
      {:else}
        <div class="flex h-full items-center justify-center text-xl text-muted" data-testid="design-loading">Getting the parts ready…</div>
      {/if}
      {#if ready && d.touched}
        <button class="press hit absolute right-3 top-3 rounded-full bg-paper px-3 py-1 text-base shadow-soft" data-testid="reset-look" onclick={askReset}>↺ Breed look</button>
      {/if}
    </div>
    <div class="contents landscape:md:order-2 landscape:md:flex landscape:md:min-h-0 landscape:md:w-[min(42%,34rem)] landscape:md:flex-col landscape:md:gap-3">
      <h1 class="order-1 font-display text-xl font-semibold leading-tight sm:text-2xl md:text-3xl">Design your {s.breed.label}</h1>
      <div class="order-3 flex gap-2" role="tablist">
        {#each tabs as t (t.id)}
          <button role="tab" aria-selected={d.tab === t.id} data-testid="tab-{t.id}"
            class={cx('press hit flex-1 rounded-tile py-2 font-display text-base font-semibold md:py-3 md:text-xl', d.tab === t.id ? 'bg-accent text-on-accent shadow-soft' : 'bg-card text-ink')}
            onclick={() => (d.tab = t.id)}>{t.label}</button>
        {/each}
      </div>
      {#key d.tab}
        <ScrollArea class="order-4 flex-1" inner="pb-2" testId="panel-{d.tab}">
          {#if ready}<Panel />{/if}
        </ScrollArea>
      {/key}
      {#if showQuote && d.quote}
        <div class="order-5 rounded-tile bg-card px-4 py-2 text-base shadow-soft" data-testid="design-quote">
          {#each d.quote.items as it, i (i)}
            <div class="flex justify-between"><span>{it.label}</span><span>S${it.amount}</span></div>
          {/each}
        </div>
      {/if}
      <div class="order-5 flex flex-wrap items-center gap-3">
        {#if d.quote}
          <button class="press hit rounded-tile bg-card px-4 py-2 font-display text-lg font-semibold shadow-soft md:text-xl" data-testid="design-price"
            aria-expanded={showQuote} onclick={() => (showQuote = !showQuote)}>S${d.quote.total.amount}</button>
        {/if}
        {#if s.bespokeEnabled}
          <PButton variant="soft" testId="make-unique" disabled={!ready} onclick={() => s.go('bespoke')}>Make it unique</PButton>
        {/if}
        <!-- on a phone it takes a row of its own when the row is full, never the screen's edge -->
        <PButton class="grow" testId="to-name" disabled={!ready} onclick={() => s.go('name')}>Next: name it ›</PButton>
      </div>
    </div>
  </div>
{/if}
