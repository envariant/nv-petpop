<script lang="ts">
  import { PButton } from '@petpop/ui-svelte';
  let { text, testId }: { text: string; testId: string } = $props();
  let done = $state(false);
  function copy() {
    void navigator.clipboard?.writeText(text).then(() => {
      done = true;
      setTimeout(() => (done = false), 1500);
    });
  }
</script>

<PButton variant="soft" {testId} onclick={copy}>{done ? 'Copied' : 'Copy'}</PButton>
