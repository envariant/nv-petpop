<script lang="ts" module>
  import { ACCOUNT, CORGI, ORDER_PAYING, ORDER_READY, PAY_OFFER, SHIBA, SPEC } from './fixtures';

  /** Session fixtures by name: story args stay primitive (Storybook shows and serialises them in the URL). */
  const chosen = { species: 'dog' as const, breed: CORGI, spec: SPEC, sessionId: 's_story' };
  export const STATES = {
    none: {},
    dog: { species: 'dog' as const },
    chosen,
    bust: { ...chosen, breed: SHIBA },
    bespoke: { ...chosen, bespokeEnabled: true },
    paying: { ...chosen, payment: PAY_OFFER },
    accepted: { ...chosen, bespokeEnabled: true, bespoke: { request_id: 'j_story', ticket: 'PP-4821', message: "We'll message you when your one-off figurine is ready." } },
  };
</script>

<script lang="ts">
  // Session state, plus (for the screens from Design on) a composition begun from the library release via MSW.
  import { onMount, untrack, type Component } from 'svelte';
  import { useDesign, type Tab } from '../stores/design.svelte';
  import { useSession, type Screen } from '../stores/session.svelte';
  import { useAccount } from '../stores/account.svelte';
  import AttractScreen from '../screens/Attract.svelte';
  import SpeciesScreen from '../screens/Species.svelte';
  import BreedScreen from '../screens/Breed.svelte';
  import DesignScreen from '../screens/Design.svelte';
  import NameScreen from '../screens/Name.svelte';
  import OrderScreen from '../screens/Order.svelte';
  import BespokeScreen from '../screens/Bespoke.svelte';
  import ContactScreen from '../screens/Contact.svelte';
  import AccountScreen from '../screens/Account.svelte';

  const SCREENS: Record<Screen, Component> = { attract: AttractScreen, species: SpeciesScreen, breed: BreedScreen, design: DesignScreen, name: NameScreen, order: OrderScreen, bespoke: BespokeScreen, contact: ContactScreen, account: AccountScreen };

  // `state` names the session fixture (STATES); here it is `fixture`, as `state` would read as a store
  let { screen, state: fixture = 'none', tab = 'shape', ordered = false, paying = false, signedIn = false }:
    { screen: Screen; state?: keyof typeof STATES; tab?: Tab; ordered?: boolean; paying?: boolean; signedIn?: boolean } = $props();
  let ready = $state(false);
  onMount(async () => {
    const p = untrack(() => ({ screen, fixture, tab, ordered, paying, signedIn }));
    const s = useSession();
    const d = useDesign();
    s.reset();
    Object.assign(s, STATES[p.fixture]);
    const acc = useAccount();
    acc.config = { email: true, phone: true, apple_client_id: 'fake', google_client_id: 'fake', dev_codes: true, fake_providers: true };
    acc.account = p.signedIn ? ACCOUNT : null;
    if (s.breed) {
      await d.begin(s.breed);
      d.setName('Biscuit');
      if (!d.bust) d.tab = p.tab; // a bust has its Colours tab alone
      if (p.ordered) d.order = p.paying ? ORDER_PAYING : ORDER_READY;
    }
    s.screen = p.screen;
    ready = true;
  });
  const View = $derived(SCREENS[screen]);
</script>

{#if ready}
  <div class="absolute inset-0" data-screen={screen}><View /></div>
{/if}
