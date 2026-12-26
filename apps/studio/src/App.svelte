<script lang="ts">
  // PetPop Studio (staff): the curation workspace and the one-off figurine flow behind a staff login.
  // Desktop first: a top bar, screens that use the width, the system keyboard; it still works on a tablet.
  import { onMount } from 'svelte';
  import { AppFrame, screenIn } from '@petpop/ui-svelte';
  import { useOnline } from './composables.svelte';
  import { SCREENS } from './screens';
  import { useSession } from './stores/session.svelte';
  import StudioBar from './components/StudioBar.svelte';
  import Login from './screens/Login.svelte';
  import Offline from './components/Offline.svelte';
  import QueuePanel from './components/QueuePanel.svelte';
  import Confirm from './components/Confirm.svelte';

  const s = useSession();
  const net = useOnline();
  let queue = $state(false);
  const Screen = $derived(SCREENS[s.screen]);
  onMount(() => void s.restore());
</script>

<AppFrame species={s.species}>
  {#if !s.user}
    <Login />
  {:else}
    <div class="flex h-full flex-col">
      <StudioBar onqueue={() => (queue = true)} />
      <main class="relative min-h-0 flex-1">
        <!-- one screen at a time: the new one slides in, the old one leaves at once -->
        {#key s.screen}
          <div in:screenIn class="absolute inset-0" data-screen={s.screen}>
            <Screen />
          </div>
        {/key}
      </main>
    </div>
  {/if}
  {#if !net.online}<Offline />{/if}
  {#if queue && s.user}<QueuePanel onclose={() => (queue = false)} />{/if}
  {#if s.user}<Confirm />{/if}
</AppFrame>
