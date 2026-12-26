// Kiosk behaviour as composables: the idle countdown, the offline watch and the five-tap staff corner.
// Call them while a component initialises; read the results through their getters (they stay reactive).
import { onDestroy, onMount } from 'svelte';
import { KioskApi } from '@petpop/core';
import { useDesign } from './stores/design.svelte';
import { useSession } from './stores/session.svelte';

/** The longest a kiosk waits for one payment before it counts as abandoned. */
const PAY_WAIT_S = 15 * 60;

/** After idleSeconds without a touch (any screen but Attract) show the countdown, then wipe the session.
 *  A customer paying on their own phone does not touch the kiosk: while the order waits for a payment the clock stands
 *  still, for as long as that payment can be made (PAY_WAIT_S at most), and starts afresh once it is made or lapses.
 *  ?idle=&countdown=&paywait= override the session policy (seconds) for tests and demos. */
export function useIdle(enabled: boolean): { readonly countdown: number | null; dismiss: () => void } {
  const s = useSession();
  const d = useDesign();
  const params = new URLSearchParams(location.search);
  let countdown = $state<number | null>(null);
  let last = Date.now();
  const touch = () => (last = Date.now());
  let timer = 0;
  let paying = { id: '', since: 0 };
  function awaitingPayment(): boolean {
    const p = d.order?.payment;
    if (s.screen !== 'order' || d.order?.status === 'failed' || p?.status !== 'pending') return false;
    if (paying.id !== p.payment_id) paying = { id: p.payment_id, since: Date.now() };
    // how long the payment lives, by the server's clock alone (the kiosk's may differ)
    const life = p.expires_at ? (Date.parse(p.expires_at) - Date.parse(p.created_at)) / 1000 : PAY_WAIT_S;
    const wait = Number(params.get('paywait') ?? (life > 0 ? Math.min(life, PAY_WAIT_S) : PAY_WAIT_S));
    return Date.now() - paying.since < wait * 1000;
  }
  onMount(() => {
    window.addEventListener('pointerdown', touch, true);
    window.addEventListener('keydown', touch, true);
    timer = window.setInterval(() => {
      if (!enabled || s.screen === 'attract') return;
      if (awaitingPayment()) {
        touch();
        countdown = null;
        return;
      }
      const idle = Number(params.get('idle') ?? s.idleSeconds);
      const cd = Number(params.get('countdown') ?? s.countdownSeconds);
      const t = (Date.now() - last) / 1000;
      if (t >= idle + cd) {
        countdown = null;
        s.reset();
      } else countdown = t >= idle ? Math.ceil(idle + cd - t) : null;
    }, 200);
  });
  // a new screen counts as a touch (the first run only reads the screen: it is not a change)
  let first = true;
  $effect.pre(() => {
    void s.screen;
    if (first) {
      first = false;
      return;
    }
    last = Date.now();
    countdown = null;
  });
  onDestroy(() => {
    window.removeEventListener('pointerdown', touch, true);
    window.removeEventListener('keydown', touch, true);
    clearInterval(timer);
  });
  return {
    get countdown() {
      return countdown;
    },
    dismiss: () => ((last = Date.now()), (countdown = null)),
  };
}

/** Polls /health; two misses in a row show "Back in a moment" until it answers again. Read `.online`. */
export function useOnline(): { readonly online: boolean } {
  let online = $state(true);
  let fails = 0;
  let timer = 0;
  const check = async () => {
    try {
      await KioskApi.health();
      fails = 0;
      online = true;
    } catch {
      fails += 1;
      if (fails >= 2) online = false;
    }
  };
  onMount(() => {
    void check();
    timer = window.setInterval(check, 2500);
  });
  onDestroy(() => clearInterval(timer));
  return {
    get online() {
      return online;
    },
  };
}

/** Five taps within 3 s. */
export function useFiveTap(onOpen: () => void): () => void {
  let taps: number[] = [];
  return () => {
    const now = Date.now();
    taps = [...taps.filter((t) => now - t < 3000), now];
    if (taps.length >= 5) {
      taps = [];
      onOpen();
    }
  };
}
