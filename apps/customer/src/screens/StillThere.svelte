<script lang="ts">
  import { PButton } from '@petpop/ui-svelte';
  import Backdrop from './Backdrop.svelte';
  let { seconds, onstay }: { seconds: number; onstay?: () => void } = $props();
</script>

<Backdrop testId="still-there">
  <div class="text-center">
    <h2 class="font-display text-4xl font-semibold md:text-5xl">Still there?</h2>
    <p class="my-4 text-xl text-muted md:text-2xl">Starting over in <b data-testid="still-there-seconds">{seconds}</b> s</p>
    <PButton testId="still-there-stay" onclick={() => onstay?.()}>I'm here!</PButton>
  </div>
</Backdrop>
