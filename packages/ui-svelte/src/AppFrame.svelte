<script lang="ts">
  import type { Snippet } from 'svelte';
  import { mode, theme } from './mode';
  let { species = null, themeName, children }: { species?: string | null; themeName?: string; children?: Snippet } = $props();
</script>

<div class="kiosk pp-frame" data-theme={themeName ?? theme()} data-species={species ?? 'dog'} data-mode={mode}>
  {@render children?.()}
</div>
