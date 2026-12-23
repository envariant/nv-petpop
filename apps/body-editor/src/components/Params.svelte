<script lang="ts">
  import * as BS from '@petpop/body-shape';
  import type { Group, TailKind } from '@petpop/body-shape';
  import { editor, HANDLE_OF } from '../lib/editor.svelte';
  import ParamRow from './ParamRow.svelte';
  import DragRow from './DragRow.svelte';

  /** a group's parameters: those set on the drawing, and those set only by number */
  const split = (g: Group) => {
    const all = BS.PARAMS.filter((p) => p[0] === g);
    return { drawn: all.filter((p) => HANDLE_OF[`${g}.${p[1]}`]), typed: all.filter((p) => !HANDLE_OF[`${g}.${p[1]}`]) };
  };

  const STORE = 'body-editor-open';
  const groups = Object.entries(BS.GROUPS) as [Group, string][];
  let open = $state<string[]>(JSON.parse(localStorage.getItem(STORE) ?? '["trunk","neck","head"]'));

  function toggle(g: string, e: Event) {
    const on = (e.currentTarget as HTMLDetailsElement).open;
    open = on ? [...new Set([...open, g])] : open.filter((x) => x !== g);
    localStorage.setItem(STORE, JSON.stringify(open));
  }
  const tailStart = $derived(editor.start(editor.cur!).tail.kind);
</script>

<section class="flex min-h-0 flex-1 flex-col border-b border-line" aria-label="Parameters">
<div class="min-h-0 flex-1 overflow-y-auto">
  {#each groups as [g, title] (g)}
    <details class="group border-b border-line" open={open.includes(g)} ontoggle={(e) => toggle(g, e)}>
      <summary class="flex cursor-pointer list-none items-center gap-2 px-4 py-2.5 font-bold [&::-webkit-details-marker]:hidden">
        <span class="w-2.5 text-faint group-open:hidden">+</span><span class="hidden w-2.5 text-faint group-open:inline">−</span>
        {title}
        {#if g === 'fore' || g === 'hind'}
          <button
            class="btn ml-auto px-2 py-0.5 text-xs font-normal"
            title="Stretch or shrink the two upper sections together so the foot just reaches the ground"
            onclick={(e) => {
              e.preventDefault();
              editor.fitLeg(g);
            }}>Fit to the ground</button
          >
        {/if}
      </summary>
      {#if g === 'tail'}
        <div class="grid grid-cols-[1fr_auto] items-center gap-2 py-1 pl-[34px] pr-4">
          <label class="flex items-baseline gap-1.5 text-[13px]" for="tail-kind">
            Tail kind
            {#if editor.shape!.tail.kind !== tailStart}
              <button
                type="button"
                class="h-[7px] w-[7px] self-center rounded-full bg-dog-head"
                title="Back to the starting value ({tailStart})"
                aria-label="Back to the starting value"
                onclick={() => editor.reset('tail', 'kind')}
              ></button>
            {/if}
          </label>
          <select id="tail-kind" class="field py-0.5 text-xs" value={editor.shape!.tail.kind}
            onchange={(e) => editor.setTail(e.currentTarget.value as TailKind)}>
            {#each BS.TAILS as t (t)}<option value={t}>{t}</option>{/each}
          </select>
        </div>
      {/if}
      {const { drawn, typed } = $derived(split(g))}
      {#if drawn.length}
        {#if editor.sliders[g]}
          {#each drawn as spec (spec[1])}<ParamRow {spec} />{/each}
        {:else}
          <div class="pb-1 pt-0.5">
            {#each drawn as spec (spec[1])}<DragRow {spec} />{/each}
          </div>
        {/if}
        <div class="flex items-center gap-2 pb-1.5 pl-[34px] pr-4 text-xs">
          <span class="text-faint">{editor.sliders[g] ? 'Also set by dragging on the drawing' : 'Set by dragging on the drawing'}</span>
          <button class="link ml-auto" onclick={() => editor.toggleSliders(g)}>{editor.sliders[g] ? 'Hide sliders' : 'Show sliders'}</button>
        </div>
      {/if}
      {#if typed.length && drawn.length}<div class="mx-4 mb-1 border-t border-grid"></div>{/if}
      {#each typed as spec (spec[1])}<ParamRow {spec} />{/each}
    </details>
  {/each}
</div>
</section>
