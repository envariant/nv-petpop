<script lang="ts">
  /** What the shape on the stage is: one of the breed's versions, or changed since the latest, or the starting shape. */
  import { editor } from '../lib/editor.svelte';

  const latest = $derived(editor.cur ? editor.latest(editor.cur) : null);
  const said = (v: string) => (v === 'right' ? 'looks right' : 'needs work');
</script>

  <div class="shrink-0 px-3.5 pb-2.5 pt-1 text-xs text-muted" data-testid="review-state">
    {#if editor.here}
      This shape is <b class="text-ink">version {editor.here.version}</b>{editor.here.version === latest?.version ? ', the latest' : ''},
      marked {said(editor.here.verdict)}. Change something, or mark it {said(editor.here.verdict === 'right' ? 'fix' : 'right')}, to
      record version {(latest?.version ?? 0) + 1}.
    {:else if latest}
      <b class="text-ink">Changed</b> since version {latest.version}. Mark it to record version {latest.version + 1}.
    {:else if editor.atStart}
      The <b class="text-ink">starting shape</b>, no versions yet. Mark it to record version 1.
    {:else}
      <b class="text-ink">Changed</b> from the starting shape. Mark it to record version 1.
    {/if}
  </div>
