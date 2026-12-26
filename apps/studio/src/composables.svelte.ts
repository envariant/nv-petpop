import { onDestroy, onMount, untrack } from 'svelte';
import { StudioApi } from '@petpop/core';

/** Polls /health; after two failures the studio shows "Back in a moment" and keeps retrying. Read `.online`. */
export function useOnline(): { readonly online: boolean } {
  let online = $state(true);
  let fails = 0;
  let timer = 0;
  const check = async () => {
    try {
      await StudioApi.health();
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

/** Run `f` now and every `ms` while the component is mounted. */
export function usePoll(f: () => unknown, ms: number): void {
  let timer = 0;
  onMount(() => {
    void f();
    timer = window.setInterval(() => void f(), ms);
  });
  onDestroy(() => clearInterval(timer));
}

/** Run `f` (untracked) whenever what `deps` reads changes, but not at first: a watcher that is not immediate. Read
 *  deeply in `deps` ($state.snapshot) to hear changes inside an object. */
export function onChange(deps: () => unknown, f: () => unknown): void {
  let first = true;
  $effect(() => {
    deps();
    if (first) {
      first = false;
      return;
    }
    untrack(() => void f());
  });
}

/** When something was made, short: "26 Dec, 14:05". */
export const when = (iso: string) => new Date(iso).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

/** "Snake_case" vocabulary to words. */
export const words = (s: string) => s.replace(/_/g, ' ');
