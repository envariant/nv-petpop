<script lang="ts">
  // One question before something the customer would lose (stores/session.svelte.ts). Escape keeps things as they are.
  import { PButton } from '@petpop/ui-svelte';
  import { useSession } from '../stores/session.svelte';
  import Backdrop from './Backdrop.svelte';
  const s = useSession();
  let box: HTMLElement | undefined = $state();
  $effect(() => box?.focus());
  const keep = () => (s.question = null);
  function yes() {
    const run = s.question?.run;
    keep();
    void run?.();
  }
</script>

<svelte:window onkeydown={(e) => s.question && e.key === 'Escape' && keep()} />

{#if s.question}
  <Backdrop testId="ask">
    <div bind:this={box} role="alertdialog" aria-modal="true" aria-labelledby="ask-title" aria-describedby="ask-body" tabindex="-1" class="text-center outline-none">
      <h2 id="ask-title" class="font-display text-3xl font-semibold md:text-4xl">{s.question.title}</h2>
      <p id="ask-body" class="my-4 text-lg text-muted md:text-xl">{s.question.body}</p>
      <div class="flex flex-wrap justify-center gap-3">
        <PButton testId="ask-no" onclick={keep}>{s.question.no}</PButton>
        <PButton variant="soft" testId="ask-yes" onclick={yes}>{s.question.yes}</PButton>
      </div>
    </div>
  </Backdrop>
{/if}
