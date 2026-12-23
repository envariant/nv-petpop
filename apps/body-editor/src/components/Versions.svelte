<script lang="ts">
  /** A breed's versions, newest first, at the bottom of the review card. Clicking one shows it. */
  import { editor } from '../lib/editor.svelte';

  const list = $derived(editor.cur ? [...editor.versions(editor.cur)].reverse() : []);
  const when = (iso: string) =>
    new Date(iso).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
</script>

<section class="flex max-h-[260px] min-h-[96px] shrink flex-col border-t border-line" aria-label="Versions">
  <div class="flex items-center gap-2 border-b border-line px-4 py-2.5">
    <h3 class="flex-1 text-xs font-bold uppercase tracking-wider text-muted">Versions · {editor.breed?.label}</h3>
    <button class="link text-xs" onclick={() => (editor.showVersions = false)} aria-label="Close the versions">Close</button>
  </div>
  <div class="min-h-0 flex-1 overflow-y-auto">
    {#each list as v (v.version)}
      <button
        class="block w-full border-l-[3px] px-4 pb-[7px] pt-1.5 text-left hover:bg-wash {editor.here?.version === v.version ? 'border-pick bg-wash' : 'border-transparent'}"
        title="Show this version"
        onclick={() => editor.showShape(v.shape)}
      >
        <span class="flex items-center gap-2 text-[13px]">
          <span class="mark h-[9px] w-[9px] {v.verdict === 'right' ? 'mark-right' : 'mark-fix'}"></span>
          <b>v{v.version}</b>
          <span>{v.verdict === 'right' ? 'Looks right' : 'Needs work'} · {v.user}</span>
          <span class="ml-auto text-xs text-faint">{when(v.created_at)}</span>
        </span>
        {#if v.notes}<span class="ml-[17px] mt-0.5 block whitespace-pre-wrap text-xs text-muted">{v.notes}</span>{/if}
      </button>
    {:else}
      <p class="px-4 py-3 text-xs text-muted">No versions yet. Marking the shape "Looks right" or "Needs work" records version 1.</p>
    {/each}
  </div>
</section>
