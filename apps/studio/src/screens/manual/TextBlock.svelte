<script lang="ts">
  import { PSection } from '@petpop/ui-svelte';
  import CopyButton from './CopyButton.svelte';
  let { title, text, testId }: { title: string; text: string; testId: string } = $props();
</script>

<PSection {title}>
  <div class="flex items-start gap-3">
    <p class="flex-1 select-all rounded-tile bg-card p-4 text-base leading-snug shadow-soft md:text-lg" data-testid={testId}>{text}</p>
    <CopyButton {text} testId="{testId}-copy" />
  </div>
</PSection>
