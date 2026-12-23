<script lang="ts">
  import { editor } from '../lib/editor.svelte';

  const list = $derived(editor.cur ? [...editor.versions(editor.cur)].reverse() : []);
  const when = (iso: string) =>
    new Date(iso).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
</script>

{#if list.length}
  <div class="max-h-[32vh] overflow-y-auto border-t border-line">
    <h3 class="mx-4 mb-1 mt-2.5 text-xs uppercase tracking-wider text-muted">Versions</h3>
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
    {/each}
  </div>
{/if}
