<script lang="ts">
  /** The verdict buttons record a new version, and wait until the shape on the stage is in none of the breed's versions. */
  import { editor } from '../lib/editor.svelte';
  import Problems from './Problems.svelte';

  const latest = $derived(editor.cur ? editor.latest(editor.cur) : null);
  const blocked = $derived(!!editor.here || editor.busy);
  const why = $derived(editor.here ? `Already version ${editor.here.version}: change a parameter first` : undefined);
</script>

<div class="shrink-0 px-3.5 pb-3 pt-2.5" aria-label="Review">
  <Problems />
  <textarea
    rows="2"
    class="field min-h-[52px] resize-y"
    placeholder="Notes: what looks wrong, what you changed"
    aria-label="Notes"
    value={editor.notes}
    oninput={(e) => editor.setNotes(e.currentTarget.value)}
  ></textarea>
  <div class="mt-2 flex gap-1.5">
    <button class="btn flex-1 font-bold enabled:border-verdict-right enabled:bg-verdict-right enabled:text-ink" disabled={blocked} title={why}
      onclick={() => editor.record('right')}>Looks right</button>
    <button class="btn flex-1 font-bold enabled:border-verdict-fix enabled:bg-verdict-fix enabled:text-ink" disabled={blocked} title={why}
      onclick={() => editor.record('fix')}>Needs work</button>
  </div>
  {#if editor.message}<div class="mt-2 text-xs text-dog-ear" role="alert">{editor.message}</div>{/if}
  <div class="mt-2 flex flex-wrap gap-x-2 gap-y-1 whitespace-nowrap text-xs">
    <span class="text-muted">Back to</span>
    <button class="link" disabled={!latest || editor.here?.version === latest.version} title="Back to the latest version"
      onclick={() => editor.toLatest()}>latest</button>
    <button class="link" disabled={editor.atStart} title="Back to the starting shape" onclick={() => editor.toStart()}>start</button>
    {#if !editor.showVersions}
      <button class="link ml-auto" onclick={() => (editor.showVersions = true)}>Versions ({editor.versions(editor.cur ?? '').length})</button>
    {/if}
  </div>
</div>
