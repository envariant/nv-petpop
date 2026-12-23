<script lang="ts">
  /** The breed's reference photographs: a row of them to choose from, the chosen one's credit (its licence asks for
   * it), and how solid the drawn dog is over it. Floats at the drawing's top right, under the toggles. */
  import { editor } from '../lib/editor.svelte';

  $effect(() => {
    if (editor.cur) void editor.loadRefs(editor.cur);
  });
  const list = $derived(editor.cur ? editor.refs[editor.cur] : undefined);
  const url = (id: string) => `/api/references/${editor.cur}/${id}.webp`;
</script>

<div
  class="pointer-events-auto absolute right-2 top-12 z-[5] w-[264px] rounded border border-line bg-paper/95 p-2.5 text-xs shadow-[0_2px_12px_rgba(29,31,35,0.10)]"
  role="group"
  aria-label="Reference photographs"
>
  {#if list === null}
    <p class="text-muted">There is no reference library on this computer. It is made by
      <code class="text-ink">scripts/breeds/reference_library.py</code>.</p>
  {:else if list === undefined}
    <p class="text-muted">Loading the photographs…</p>
  {:else if list.length === 0}
    <p class="text-muted">No side-view photograph of this breed passed the checks, so there is nothing to lay under it.</p>
  {:else}
    <div class="mb-1.5 flex items-baseline justify-between">
      <span class="font-semibold text-ink">Reference photographs</span>
      <span class="text-faint">{list.length}</span>
    </div>
    <div class="-mx-0.5 flex gap-1.5 overflow-x-auto px-0.5 pb-1.5" role="listbox" aria-label="Choose a photograph">
      {#each list as r (r.id)}
        {const on = $derived(editor.ref?.id === r.id)}
        <button
          class="relative grid h-14 w-14 shrink-0 place-items-center overflow-hidden rounded border bg-white
            {on ? 'border-pick ring-1 ring-pick' : 'border-line hover:border-faint'}"
          role="option"
          aria-selected={on}
          title="{r.picked ? 'The photograph the outline was traced from. ' : ''}{r.source.author}, {r.source.licence}"
          onclick={() => editor.chooseRef(r.id)}
        >
          <img src={url(r.id)} alt="" loading="lazy" class="max-h-full max-w-full object-contain" draggable="false" />
          {#if r.picked}<span class="absolute left-0.5 top-0.5 h-1.5 w-1.5 rounded-full bg-dog-head" aria-hidden="true"></span>{/if}
        </button>
      {/each}
    </div>
    {#if editor.ref}
      <p class="truncate text-muted" title="{editor.ref.source.file.replace(/^File:/, '')}">
        Photo: <a class="text-ink underline decoration-line underline-offset-2 hover:decoration-ink" href={editor.ref.source.page}
          target="_blank" rel="noopener noreferrer">{editor.ref.source.author || 'unknown author'}</a>, {editor.ref.source.licence}{editor.ref.flipped ? ', mirrored' : ''}
      </p>
    {/if}
    <label class="mt-2 block">
      <span class="flex justify-between text-muted"><span>Photograph</span><span class="tabular-nums text-ink">Drawing {Math.round(editor.shapeOpacity * 100)}%</span></span>
      <input
        type="range" min="0" max="1" step="0.01" class="w-full"
        value={editor.shapeOpacity}
        oninput={(e) => editor.setShapeOpacity(+(e.currentTarget as HTMLInputElement).value)}
        aria-label="How solid the drawing is over the photograph"
      />
    </label>
  {/if}
</div>
