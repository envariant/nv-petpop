<script lang="ts">
  // One Studio screen with the top bar; once mounted, the stores are reset and `setup` (a story's fixture) fills them.
  import { onMount } from 'svelte';
  import { setStaffToken } from '@petpop/core';
  import { SCREENS } from '../screens';
  import StudioBar from '../components/StudioBar.svelte';
  import { useSession, type Screen } from '../stores/session.svelte';
  import { useProfiles } from '../stores/profiles.svelte';
  import { PROFILES } from '../mocks/handlers';
  let { screen, setup }: { screen: Screen; setup?: () => void } = $props();
  const OPERATOR = { username: 'operator', role: 'operator' as const };
  let ready = $state(false);
  onMount(() => {
    const s = useSession();
    s.clearFigure();
    s.user = OPERATOR;
    setStaffToken('mock.operator'); // the MSW handlers' staff token
    Object.assign(useProfiles(), { offered: PROFILES, choice: 'tripo-manual', pipeline: 'multiview', options: { hd_texture: true, hd_geometry: false, quad: false } });
    setup?.();
    s.screen = screen;
    ready = true;
  });
  const Current = $derived(SCREENS[screen]);
</script>

{#if ready}
  <div class="flex h-full flex-col">
    <StudioBar />
    <main class="relative min-h-0 flex-1"><div class="absolute inset-0" data-screen={screen}><Current /></div></main>
  </div>
{/if}
