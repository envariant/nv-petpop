<script lang="ts">
  import { editor } from '../lib/editor.svelte';
  import type { Filter } from '../lib/types';

  const FILTERS: [Filter, string][] = [['all', 'All'], ['todo', 'To do'], ['right', 'Right'], ['fix', 'Needs work']];
  const MARK = { right: 'mark-right', fix: 'mark-fix', draft: 'mark-draft', '': '' } as const;

  const total = $derived(editor.order.length);
  const done = $derived(editor.order.filter((id) => editor.verdict(id)).length);
  const fix = $derived(editor.order.filter((id) => editor.verdict(id) === 'fix').length);
  const rows = $derived(editor.visible());

  let list: HTMLElement | undefined = $state();
  $effect(() => {
    void editor.cur;
    list?.querySelector('[aria-current="true"]')?.scrollIntoView({ block: 'nearest' });
  });
</script>

<aside class="flex min-h-0 flex-col border-r border-line">
  <div class="px-4 py-3.5">
    <h1 class="mb-0.5 text-lg font-bold">Breed bodies</h1>
    <div class="text-xs text-muted">{done} of {total} have a version · {fix} need work</div>
    <div class="mb-2.5 mt-2 h-[3px] bg-grid"><i class="block h-full bg-dog-body" style:width="{(100 * done) / Math.max(total, 1)}%"></i></div>
    <input class="field" type="search" placeholder="Find a breed" aria-label="Find a breed" bind:value={editor.query} />
    <div class="mt-2 flex border border-line">
      {#each FILTERS as [f, label], i (f)}
        <button
          class="flex-auto whitespace-nowrap px-1.5 py-[5px] text-xs {i ? 'border-l border-line' : ''} {editor.filter === f ? 'bg-ink text-paper' : 'hover:bg-wash'}"
          aria-pressed={editor.filter === f}
          onclick={() => (editor.filter = f)}>{label}</button
        >
      {/each}
    </div>
  </div>
  <nav class="flex-1 overflow-y-auto border-t border-line" bind:this={list}>
    {#each rows as b (b.id)}
      {const l = $derived(editor.latest(b.id))}
      <div class="flex items-center hover:bg-wash {b.id === editor.cur ? 'bg-wash' : ''}">
        <button
          class="flex min-w-0 flex-1 items-center gap-2 whitespace-nowrap py-[5px] pl-4 text-left {b.id === editor.cur ? 'font-bold' : ''}"
          aria-current={b.id === editor.cur}
          onclick={() => editor.open(b.id)}
        >
          <span class="w-[26px] flex-none text-right text-xs font-normal tabular-nums text-faint">{b.n}</span>
          <span class="flex-1 overflow-hidden text-ellipsis">{b.label}</span>
        </button>
        <!-- the version and its mark: open this breed's versions -->
        <button
          class="flex flex-none items-center gap-1.5 rounded py-[5px] pl-2 pr-2 hover:text-ink {editor.showVersions && b.id === editor.cur ? 'text-pick' : 'text-faint'}"
          title={editor.entries[b.id]?.draft ? 'Unsaved changes · show the versions' : 'Show the versions'}
          aria-label="Versions of {b.label}"
          data-versions={b.id}
          onclick={() => editor.openVersions(b.id)}
        >
          <span class="w-[22px] flex-none text-right text-[11px] tabular-nums">{l ? `v${l.version}` : ''}</span>
          <span class="mark {MARK[editor.status(b.id)]}"></span>
        </button>
        <!-- the last column, the reference photographs: a small photograph where the breed has any -->
        {const n = $derived(editor.refCounts?.[b.id] ?? 0)}
        <span class="w-[13px] flex-none pr-4 box-content {b.id === editor.cur ? 'text-muted' : 'text-faint'}"
          title={n ? `${n} reference photograph${n > 1 ? 's' : ''}` : undefined} data-refs={n || undefined}>
          {#if n}
            <svg viewBox="0 0 20 20" class="block h-[13px] w-[13px]" fill="none" stroke="currentColor" stroke-width="1.8"
              stroke-linecap="round" stroke-linejoin="round" aria-label="{n} reference photograph{n > 1 ? 's' : ''}" role="img">
              <rect x="2.5" y="3.5" width="15" height="13" rx="1.5" />
              <path d="m2.5 14 4.5-4.5 3.5 3.5 2.5-2.5 4.5 4.5" />
            </svg>
          {/if}
        </span>
      </div>
    {/each}
  </nav>
  <div class="flex items-center gap-2 border-t border-line px-4 py-3.5 text-xs">
    <span class="flex-1 text-muted">Signed in as <b class="text-ink">{editor.me}</b></span>
    <button class="btn" onclick={() => editor.logout()}>Sign out</button>
  </div>
</aside>
