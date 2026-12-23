<script lang="ts">
  /** The verdict buttons record a new version, and wait until the shape on the stage is in none of the breed's versions. */
  import { editor } from '../lib/editor.svelte';

  const latest = $derived(editor.cur ? editor.latest(editor.cur) : null);
  const blocked = $derived(!!editor.here || editor.busy);
  const why = $derived(editor.here ? `Already version ${editor.here.version}: change a parameter first` : undefined);
</script>

<div class="border-t border-line px-4 py-3">
  <div class="mb-2 text-xs text-muted" data-testid="review-state">
    {#if editor.here}
      This shape is <b class="text-ink">version {editor.here.version}</b>{editor.here.version === latest?.version ? ', the latest' : ''}.
      Change something to record a new version.
    {:else if latest}
      <b class="text-ink">Changed</b> since version {latest.version}. Mark it to record version {latest.version + 1}.
    {:else if editor.atStart}
      The <b class="text-ink">starting shape</b>, no versions yet. Mark it to record version 1.
    {:else}
      <b class="text-ink">Changed</b> from the starting shape. Mark it to record version 1.
    {/if}
  </div>
  <textarea
    class="field min-h-[70px] resize-y"
    placeholder="Notes for this version: what looks wrong, what you changed"
    aria-label="Notes"
    value={editor.notes}
    oninput={(e) => editor.setNotes(e.currentTarget.value)}
  ></textarea>
  <div class="mt-2 flex gap-1.5">
    <button class="btn flex-1 font-bold enabled:border-dog-body enabled:bg-dog-body enabled:text-paper" disabled={blocked} title={why}
      onclick={() => editor.record('right')}>Looks right</button>
    <button class="btn flex-1 font-bold enabled:border-dog-head enabled:bg-dog-head enabled:text-ink" disabled={blocked} title={why}
      onclick={() => editor.record('fix')}>Needs work</button>
  </div>
  {#if editor.message}<div class="mt-2 text-xs text-dog-ear" role="alert">{editor.message}</div>{/if}
  <div class="mt-2 flex gap-3.5 text-xs">
    <button class="link" disabled={!latest || editor.here?.version === latest.version} onclick={() => editor.toLatest()}>
      Back to the latest version</button>
    <button class="link" disabled={editor.atStart} onclick={() => editor.toStart()}>Back to the starting shape</button>
  </div>
</div>
