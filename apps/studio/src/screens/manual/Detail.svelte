<script lang="ts">
  // One manual task: the steps, the prompt and settings to copy, the input files, the API request it replaces, and the
  // upload (one file, or one per view for a multiview task) that resumes the job.
  import { untrack } from 'svelte';
  import type { ManualTask } from '@petpop/core';
  import { PButton, PRow, PSection } from '@petpop/ui-svelte';
  import { useManual } from '../../stores/manual.svelte';
  import CopyButton from './CopyButton.svelte';
  import SlotUpload from './SlotUpload.svelte';
  import TextBlock from './TextBlock.svelte';
  let { t }: { t: ManualTask } = $props();
  const m = useManual();
  let input: HTMLInputElement | undefined = $state();
  let file = $state<File | null>(null);
  // another task: its own file
  $effect.pre(() => {
    void t.task_id;
    untrack(() => (file = null));
  });
  async function send() {
    if (!file) return;
    if ((await m.submit(file)) && input) input.value = '';
  }
</script>

<div data-testid="manual-detail">
  <PSection title="{t.vendor}: {t.title}">
    <ol class="list-decimal pl-6 text-base leading-relaxed md:text-lg" data-testid="manual-steps">{#each t.instructions as st (st)}<li>{st}</li>{/each}</ol>
  </PSection>
  {#if t.prompt}<TextBlock title="Prompt" text={t.prompt} testId="manual-prompt" />{/if}
  {#if t.negative_prompt}<TextBlock title="Negative prompt" text={t.negative_prompt} testId="manual-negative" />{/if}
  {#if t.settings.length}
    <PSection title="Settings">
      <ul class="rounded-tile bg-card p-4 font-mono text-sm shadow-soft md:text-base" data-testid="manual-settings">{#each t.settings as st (st)}<li>{st}</li>{/each}</ul>
    </PSection>
  {/if}
  {#if t.inputs.length}
    <PSection title="Files to upload to the vendor">
      <PRow>
        {#each t.inputs as i (i.name)}
          <a href={i.url} download={i.name} class="hit flex flex-col items-center gap-1 rounded-tile bg-card p-3 text-sm shadow-soft" data-testid="manual-input-{i.name}">
            <img src={i.url} alt={i.name} class="h-28 w-28 rounded-2xl bg-paper object-contain" />{i.name} ↓
          </a>
        {/each}
      </PRow>
    </PSection>
  {/if}
  <PSection title="The API request this replaces">
    <details class="rounded-tile bg-card p-4 text-sm shadow-soft md:text-base">
      <summary class="hit">{t.route} · {t.manifest}</summary>
      <pre class="mt-2 overflow-x-auto whitespace-pre-wrap text-sm" data-testid="manual-request">{JSON.stringify(t.request, null, 1)}</pre>
      <CopyButton text={JSON.stringify(t.request, null, 1)} testId="manual-request-copy" />
    </details>
  </PSection>
  {#if t.status === 'pending' && (t.expects.slots ?? []).length}
    <PSection title="Upload each view ({t.expects.accept.join(', ')}); the job continues once all {(t.expects.slots ?? []).length} are in" testId="manual-slots">
      {#each t.expects.slots ?? [] as slot (slot)}<SlotUpload {t} {slot} />{/each}
    </PSection>
  {:else if t.status === 'pending'}
    <PSection title="Upload the {t.expects.kind === 'model' ? '3D model' : 'image'} ({t.expects.accept.join(', ')})">
      <div class="flex flex-wrap items-center gap-4">
        <input bind:this={input} type="file" accept={t.expects.accept.join(',')} class="min-w-0 flex-1 text-base" data-testid="manual-file"
          onchange={(e) => (file = e.currentTarget.files?.[0] ?? null)} />
        <PButton disabled={!file || m.busy} testId="manual-submit" onclick={send}>{m.busy ? 'Uploading…' : 'Send to the job'}</PButton>
      </div>
    </PSection>
  {:else}
    <p class="text-base text-muted md:text-lg" data-testid="manual-submitted">Output received: {t.result_name}</p>
  {/if}
</div>
