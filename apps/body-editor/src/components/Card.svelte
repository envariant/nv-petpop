<script lang="ts">
  /** The one card on the drawing, at its bottom right or left: what the shape is, then the parameters, the notes and
   * verdicts, and the versions. It grows as the parameters or versions open, and the drawing moves out of its way.
   * Its grip drags it across; let go and it snaps to the nearer side, which is remembered. */
  import { editor } from '../lib/editor.svelte';
  import Params from './Params.svelte';
  import Review from './Review.svelte';
  import Status from './Status.svelte';
  import Versions from './Versions.svelte';

  let card: HTMLDivElement | undefined = $state();
  let dx = $state(0);
  let from = $state<number | null>(null);

  function grab(e: PointerEvent) {
    from = e.clientX;
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    e.preventDefault();
  }
  function move(e: PointerEvent) {
    if (from !== null) dx = e.clientX - from;
  }
  function drop() {
    if (from === null || !card) return;
    const r = card.getBoundingClientRect(), p = card.offsetParent!.getBoundingClientRect();
    editor.setCardSide(r.left + r.width / 2 < p.left + p.width / 2 ? 'left' : 'right');
    from = null;
    dx = 0;
  }
  const right = $derived(editor.cardSide === 'right');
</script>

<!-- on the right it starts below the display toggles, so open it never covers them -->
<div class="pointer-events-none absolute bottom-2 z-[4] flex flex-col justify-end {right ? 'right-2 top-12' : 'left-2 top-2'}">
  <div
    bind:this={card}
    class="pointer-events-auto flex max-h-full flex-col rounded border border-line bg-paper/95 shadow-[0_6px_24px_rgba(29,31,35,0.10)]
      {editor.showParams ? 'w-[360px]' : 'w-[320px]'} {from === null ? 'transition-transform duration-150' : 'shadow-[0_10px_32px_rgba(29,31,35,0.18)]'}"
    style:transform="translateX({dx}px)"
    bind:clientWidth={editor.cardW} bind:clientHeight={editor.cardH}
  >
    <!-- svelte-ignore a11y_no_static_element_interactions -->
    <div
      class="flex h-3.5 shrink-0 cursor-grab touch-none items-center justify-center rounded-t text-faint hover:bg-wash hover:text-muted active:cursor-grabbing"
      title="Drag to move the card to the other side"
      onpointerdown={grab}
      onpointermove={move}
      onpointerup={drop}
      onpointercancel={drop}
    >
      <svg viewBox="0 0 24 6" class="h-1.5 w-6" fill="currentColor" aria-hidden="true">
        {#each [3, 9, 15, 21] as x (x)}<circle cx={x} cy="1.5" r="1.1" /><circle cx={x} cy="4.5" r="1.1" />{/each}
      </svg>
    </div>
    <Status />
    <button
      class="flex w-full shrink-0 items-center gap-2 border-y border-line px-3.5 py-2 text-left text-xs font-bold uppercase tracking-wider text-muted hover:bg-wash"
      aria-expanded={editor.showParams}
      onclick={() => editor.toggleParams()}
    >
      <span class="w-2.5 text-faint">{editor.showParams ? '−' : '+'}</span>
      Parameters
      {#if editor.changes}<span class="font-normal normal-case tracking-normal">({editor.changes} changed)</span>{/if}
    </button>
    {#if editor.showParams}{#key editor.cur}<Params />{/key}{/if}
    <Review />
    {#if editor.showVersions}<Versions />{/if}
  </div>
</div>
