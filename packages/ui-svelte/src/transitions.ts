// Screen and overlay transitions. Only the incoming element animates: the outgoing one leaves at once, so a screen
// on its way out never takes a tap and two screens never share the page (their test ids would collide), as Vue's
// out-in mode guaranteed before.
import { cubicOut } from 'svelte/easing';
import type { TransitionConfig } from 'svelte/transition';

/** A new screen slides in from the right (2rem, so it scales with the mode's type scale) as it fades in. */
export function screenIn(_node: Element, { duration = 200 }: { duration?: number } = {}): TransitionConfig {
  return { duration, easing: cubicOut, css: (t) => `opacity: ${t}; transform: translateX(${(1 - t) * 2}rem)` };
}

/** An overlay fades in. */
export function fadeIn(_node: Element, { duration = 200 }: { duration?: number } = {}): TransitionConfig {
  return { duration, css: (t) => `opacity: ${t}` };
}
