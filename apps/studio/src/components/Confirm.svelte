<script lang="ts">
  // The question on top of everything (stores/confirm.svelte.ts). Escape and Cancel leave things as they are.
  import { PButton } from '@petpop/ui-svelte';
  import { useConfirm } from '../stores/confirm.svelte';
  import Backdrop from './Backdrop.svelte';
  const c = useConfirm();
  let box = $state<HTMLElement | null>(null);
  $effect(() => box?.focus());
</script>

<svelte:window onkeydown={(e) => c.question && e.key === 'Escape' && c.cancel()} />

{#if c.question}
  <Backdrop testId="confirm">
    <div bind:this={box} role="alertdialog" aria-modal="true" aria-labelledby="confirm-title" aria-describedby="confirm-body" tabindex="-1"
      class="w-full max-w-xl rounded-tile bg-paper p-6 shadow-soft outline-none md:p-8">
      <h2 id="confirm-title" class="font-display text-2xl font-semibold md:text-3xl">{c.question.title}</h2>
      <p id="confirm-body" class="mb-6 mt-2 text-lg text-muted">{c.question.body}</p>
      <div class="flex flex-wrap gap-3">
        {#each c.question.actions as a, i (a.testId)}
          <PButton variant={i === 0 ? 'primary' : 'soft'} testId={a.testId} onclick={() => c.choose(a)}>{a.label}</PButton>
        {/each}
        <PButton variant="ghost" testId="confirm-cancel" onclick={c.cancel}>{c.question.cancel ?? 'Cancel'}</PButton>
      </div>
    </div>
  </Backdrop>
{/if}
