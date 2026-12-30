<script lang="ts">
  // One-off figurine, step 6: live progress with the real intermediate previews, then the result.
  import { onDestroy, untrack } from 'svelte';
  import { subscribeJob } from '@petpop/core';
  import { GlbView, PButton, PTitle, cx, fadeIn } from '@petpop/ui-svelte';
  import { rerun } from '../stores/spend';
  import { useSession } from '../stores/session.svelte';
  const s = useSession();
  const STAGES = [
    { id: 'A', label: 'Reading the description' },
    { id: 'B', label: 'Concept sketch' },
    { id: 'C', label: 'Four views' },
    { id: 'D', label: 'Sculpting' },
    { id: 'E', label: 'Fitting the figure' },
    { id: 'F', label: 'Painting and print prep' },
  ];
  const ORDER = ['queued', 'A', 'control', 'B', 'C', 'D', 'E', 'F', 'done'];
  let unsubscribe: (() => void) | null = null;
  let timer = 0;
  $effect.pre(() => {
    const id = s.jobId;
    untrack(() => {
      unsubscribe?.();
      clearTimeout(timer); // another figurine was opened: the last one's result no longer follows
      unsubscribe = id ? subscribeJob(id, s.onEvent, s.onJob) : null;
    });
  });
  const last = $derived(s.events[s.events.length - 1]);
  const status = $derived(s.job?.status ?? last?.status ?? 'queued');
  const stage = $derived(last?.stage ?? s.job?.stage ?? 'queued');
  const pct = $derived(Math.max(last?.pct ?? 0, s.job?.pct ?? 0));
  const done = $derived(status === 'done' || status === 'fulfilled');
  const failed = $derived(status === 'failed');
  // a derived boolean: the effect runs when it turns, not on every job update
  const ready = $derived(done && !!s.job);
  $effect.pre(() => {
    if (ready) untrack(() => (timer = window.setTimeout(() => s.go('result'), 1200)));
  });
  onDestroy(() => {
    unsubscribe?.();
    clearTimeout(timer);
  });
  let retrying = $state(false);
  async function busy(what: () => Promise<void>) {
    retrying = true;
    try {
      await what();
    } finally {
      retrying = false;
    }
  }
  function retry() {
    const id = s.jobId; // the figurine the question is about: another may be opened before the answer
    void busy(() => rerun(s.job, name, false, () => busy(async () => {
      if (s.jobId === id) await s.retry();
    })));
  }
  const p = $derived(s.previews);
  const views = $derived(['view_front', 'view_left', 'view_back', 'view_right'].filter((k) => p[k]));
  const name = $derived((s.spec as { pet_name?: string } | null)?.pet_name ?? 'your pet');
  const stateOf = (id: string) => (ORDER.indexOf(stage) > ORDER.indexOf(id) || done ? 'done' : stage === id && !done ? 'current' : 'todo');
</script>

<div class="mx-auto flex h-full max-w-6xl flex-col px-4 pb-6 pt-6 md:px-8 md:pt-8" data-testid="generating" data-status={status}>
  <PTitle sub={failed ? undefined : 'This takes two to four minutes. Watch it come together.'}>
    {failed ? 'That one got stuck' : done ? `${name} is ready!` : `Making ${name}…`}
  </PTitle>
  {#if status === 'waiting'}
    <div class="mb-4 flex flex-wrap items-center justify-between gap-4 rounded-tile bg-card p-5 text-lg shadow-soft" data-testid="waiting-operator">
      <span>This figurine is waiting for you: run its request in Tripo Studio and upload the output.</span>
      <button class="hit font-display text-ink underline" data-testid="open-manual" onclick={() => s.go('manual')}>Manual tasks ›</button>
    </div>
  {/if}
  {#if status === 'queued'}
    <div class="mb-4 rounded-tile bg-card p-5 text-xl shadow-soft" data-testid="queue-position">
      You're <b>#{last?.queue_position ?? s.job?.queue_position ?? 1}</b> in the queue. Another figurine is being made first.
    </div>
  {/if}
  <div class="mb-3 h-4 shrink-0 overflow-hidden rounded-full bg-line" role="progressbar" aria-valuenow={pct} aria-valuemin="0" aria-valuemax="100">
    <div class="h-full bg-accent transition-[width] duration-500" style:width="{pct}%"></div>
  </div>
  <p class="mb-4 text-lg" data-testid="progress-message" aria-live="polite">{last?.message ?? s.job?.message ?? 'Starting…'}</p>
  <div class="flex min-h-0 flex-1 flex-col gap-4 lg:flex-row">
    <div class="relative min-h-[16rem] flex-1 overflow-hidden rounded-tile bg-card shadow-soft" data-testid="preview-stage">
      <!-- each preview fades in as it replaces the one before (only the incoming one animates) -->
      {#if p.glb && done}
        <div class="absolute inset-0" in:fadeIn><GlbView url={p.glb} fallbackImage={p.thumbnail} /></div>
      {:else if p.shape}
        <div class="absolute inset-0" data-testid="preview-shape" in:fadeIn>
          <GlbView url={p.shape} />
          <span class="absolute bottom-4 left-4 rounded-full bg-ink/80 px-3 py-0.5 text-sm text-paper">Raw shape</span>
        </div>
      {:else if views.length}
        <div class="absolute inset-0 grid grid-cols-2 grid-rows-2 gap-3 p-4" data-testid="preview-views" in:fadeIn>
          {#each views as k (k)}<img src={p[k]} alt={k.replace('_', ' ')} class="h-full min-h-0 w-full min-w-0 rounded-2xl bg-paper object-contain" />{/each}
        </div>
      {:else if p.concept}
        <img src={p.concept} alt="concept" class="absolute inset-0 h-full w-full object-contain p-4" data-testid="preview-concept" in:fadeIn />
      {:else}
        <div class="pulse absolute inset-0 flex items-center justify-center text-8xl" in:fadeIn>{s.species === 'cat' ? '🐱' : '🐶'}</div>
      {/if}
    </div>
    <ol class="grid shrink-0 grid-cols-2 gap-2 text-base sm:grid-cols-3 lg:w-72 lg:grid-cols-1">
      {#each STAGES as st (st.id)}
        <li data-testid="stage-{st.id}" data-state={stateOf(st.id)}
          class={cx('rounded-2xl px-3 py-2', stateOf(st.id) === 'done' ? 'bg-accent/15 text-ink' : stateOf(st.id) === 'current' ? 'bg-accent text-on-accent' : 'bg-card text-muted')}>
          {stateOf(st.id) === 'done' ? '✓ ' : ''}{st.label}
        </li>
      {/each}
    </ol>
  </div>
  {#if failed}
    <div class="mt-4 flex flex-wrap items-center gap-4" data-testid="generate-failed">
      <p class="flex-1 text-lg text-muted">{s.job?.error ?? 'Something went wrong.'}{#if s.error}{' '}<b class="text-danger" data-testid="retry-error">{s.error}</b>{/if}</p>
      <PButton disabled={retrying} testId="generate-retry" onclick={retry}>{retrying ? 'Starting…' : 'Try again'}</PButton>
      <PButton variant="soft" onclick={() => s.go('build')}>Back to Build</PButton>
    </div>
  {/if}
</div>
