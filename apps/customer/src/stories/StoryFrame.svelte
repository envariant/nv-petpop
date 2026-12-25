<script lang="ts">
  // Every story in the app's frame: the toolbar's visual direction, and the session's species as on a device.
  import type { Snippet } from 'svelte';
  import { AppFrame } from '@petpop/ui-svelte';
  import { useSession } from '../stores/session.svelte';
  let { themeName, children }: { themeName?: string; children?: Snippet } = $props();
  const session = useSession();
</script>

<div style="height:100vh">
  <AppFrame species={session.species ?? 'dog'} {themeName}>
    <div class="relative h-full">{@render children?.()}</div>
  </AppFrame>
</div>
