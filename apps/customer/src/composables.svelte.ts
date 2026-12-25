// Kiosk behaviour as composables: the idle countdown, the offline watch and the five-tap staff corner.
// Call them while a component initialises; read the results through their getters (they stay reactive).
import { onDestroy, onMount } from 'svelte';
import { KioskApi } from '@petpop/core';
import { useSession } from './stores/session.svelte';

/** After idleSeconds without a touch (any screen but Attract) show the countdown, then wipe the session.
 *  ?idle=&countdown= override the session policy (seconds) for tests and demos. */
export function useIdle(enabled: boolean): { readonly countdown: number | null; dismiss: () => void } {
  const s = useSession();
  const params = new URLSearchParams(location.search);
  let countdown = $state<number | null>(null);
  let last = Date.now();
  const touch = () => (last = Date.now());
  let timer = 0;
  onMount(() => {
    window.addEventListener('pointerdown', touch, true);
    window.addEventListener('keydown', touch, true);
    timer = window.setInterval(() => {
      if (!enabled || s.screen === 'attract') return;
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
