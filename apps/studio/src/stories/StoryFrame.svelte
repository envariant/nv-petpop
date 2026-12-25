<script lang="ts">
  // The stories' decorator: the app frame in the toolbar's visual direction, the species from the session.
  import type { Snippet } from 'svelte';
  import { AppFrame } from '@petpop/ui-svelte';
  import { useSession } from '../stores/session.svelte';
  let { theme, children }: { theme?: string; children?: Snippet } = $props();
  const session = useSession();
</script>

<div style="height:100vh">
  <AppFrame species={session.species ?? 'dog'} themeName={theme}>{@render children?.()}</AppFrame>
</div>
