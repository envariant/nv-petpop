<script lang="ts">
  // PetPop customer app: library mode, one screen at a time, responsive from phones to desktops and
  // kiosks. Kiosk mode adds the idle wipe and the five-tap staff panel. It never depends on the GenAI host.
  import { onMount } from 'svelte';
  import { AppFrame, isKiosk, screenIn } from '@petpop/ui-svelte';
  import { useBrowserBack, useFiveTap, useIdle, useOnline } from './composables.svelte';
  import { useSession } from './stores/session.svelte';
  import { useAccount } from './stores/account.svelte';
  import Attract from './screens/Attract.svelte';
  import Species from './screens/Species.svelte';
  import BreedScreen from './screens/Breed.svelte';
  import Design from './screens/Design.svelte';
  import NameScreen from './screens/Name.svelte';
  import Order from './screens/Order.svelte';
  import Contact from './screens/Contact.svelte';
  import AccountScreen from './screens/Account.svelte';
  import Bespoke from './screens/Bespoke.svelte';
  import Ask from './screens/Ask.svelte';
  import StillThere from './screens/StillThere.svelte';
  import Offline from './screens/Offline.svelte';
  import StaffPanel from './screens/StaffPanel.svelte';
  import PhoneResult from './screens/PhoneResult.svelte';

  const s = useSession();
  const screens = { attract: Attract, species: Species, breed: BreedScreen, design: Design, name: NameScreen, contact: Contact, order: Order, bespoke: Bespoke, account: AccountScreen };
  const Screen = $derived(screens[s.screen]);
  const account = useAccount();
  onMount(() => void account.load()); // the sign-in options, and in the app a remembered sign-in
  const resultToken = location.pathname.startsWith('/r/') ? decodeURIComponent(location.pathname.slice(3)) : null;
  // Where HitPay's card checkout returns the customer; the order itself updates in the app or on the kiosk.
  const paidPage = location.pathname === '/paid';
  const idle = useIdle(isKiosk);
  const net = useOnline();
  useBrowserBack(!isKiosk && !resultToken && !paidPage);
  // Name, checkout and Make it unique have their own Back beside their fields
  const back = $derived(s.screen === 'breed' || s.screen === 'design');
  let staff = $state(false);
  const corner = useFiveTap(() => (staff = true));
</script>

{#if resultToken}
  <PhoneResult token={resultToken} />
{:else if paidPage}
  <AppFrame species="dog">
    <div class="flex h-full flex-col items-center justify-center gap-4 px-6 text-center" data-testid="paid-page">
      <div class="font-display text-5xl font-semibold">Pet<span class="text-accent">Pop</span></div>
      <h1 class="font-display text-3xl font-semibold">Thank you!</h1>
      <p class="max-w-md text-lg text-muted">Your payment is on its way to us. Go back to the PetPop app or the kiosk: your ticket appears there as soon as it is confirmed.</p>
    </div>
  </AppFrame>
{:else}
  <AppFrame species={s.species}>
    <div class="flex h-full flex-col">
      {#if s.screen !== 'attract'}
        <header class="flex shrink-0 items-center justify-between px-4 pt-2 md:px-8 md:pt-4">
          <div class="flex items-center gap-1">
            {#if back}<button data-testid="back" class="hit rounded-full bg-card px-4 py-1 font-display text-base font-semibold shadow-soft md:text-lg" onclick={s.back}>‹ Back</button>{/if}
            <button aria-label="Start over" data-testid="home" class="hit whitespace-nowrap rounded-full px-3 py-1 text-base text-muted md:text-lg" onclick={s.startOver}>
              ✕<span class={back && !isKiosk ? 'max-sm:hidden' : ''}>{' '}Start over</span>
            </button>
          </div>
          <div class="flex items-center gap-3">
            {#if !isKiosk && s.screen !== 'account'}
              <button class="hit max-w-[8rem] truncate rounded-full bg-card px-3 py-1 text-base shadow-soft md:max-w-[14rem] md:text-lg" data-testid="account-button" onclick={s.openAccount}>
                {account.account ? (account.account.name || 'Account') : 'Sign in'}
              </button>
            {/if}
            <span class="font-display text-xl font-semibold md:text-2xl">Pet<span class="text-accent">Pop</span></span>
          </div>
        </header>
      {/if}
      {#if !isKiosk && s.screen === 'attract'}
        <button class="hit absolute right-4 top-4 z-10 rounded-full bg-card px-4 py-2 text-base shadow-soft md:text-lg" data-testid="account-button" onclick={s.openAccount}>
          {account.account ? (account.account.name || 'Account') : 'Sign in'}
        </button>
      {/if}
      <main class="relative min-h-0 flex-1">
        {#key s.screen}
          <div in:screenIn class="absolute inset-0" data-screen={s.screen}>
            <Screen />
          </div>
        {/key}
      </main>
    </div>
    {#if isKiosk}
      <button aria-label="Staff" data-testid="staff-corner" class="absolute right-0 top-0 z-50 h-20 w-20 opacity-0" onclick={corner}></button>
    {/if}
    {#if s.question}
      <Ask />
    {/if}
    {#if idle.countdown !== null}
      <StillThere seconds={idle.countdown} onstay={idle.dismiss} />
    {/if}
    {#if !net.online}
      <Offline />
    {/if}
    {#if staff}
      <StaffPanel onclose={() => (staff = false)} />
    {/if}
  </AppFrame>
{/if}
