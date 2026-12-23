<script lang="ts">
  /** The one card on the drawing, at its bottom right: what the shape is, then the parameters, the notes and verdicts,
   * and the versions. It grows as the parameters or versions open, and the drawing moves left to keep clear of it. */
  import { editor } from '../lib/editor.svelte';
  import Params from './Params.svelte';
  import Review from './Review.svelte';
  import Status from './Status.svelte';
  import Versions from './Versions.svelte';
</script>

<div class="pointer-events-none absolute inset-y-2 right-2 z-[4] flex flex-col justify-end">
  <div
    class="pointer-events-auto flex max-h-full flex-col rounded border border-line bg-paper/95 shadow-[0_6px_24px_rgba(29,31,35,0.10)]
      {editor.showParams ? 'w-[360px]' : 'w-[320px]'}"
    bind:clientWidth={editor.cardW} bind:clientHeight={editor.cardH}
  >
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
