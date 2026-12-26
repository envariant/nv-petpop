<script lang="ts">
  // A scrolling area that says so: a visible scrollbar, and while there is more below, a "More" button that scrolls to
  // it (touch screens hide scrollbars, and nobody guesses that a kiosk scrolls). `class` lays out the area in its
  // parent, `inner` its content.
  import { onMount, type Snippet } from 'svelte';
  import { cx } from './mode';
  let { testId, class: className, inner, children }: { testId?: string; class?: string; inner?: string; children?: Snippet } = $props();
  let el: HTMLDivElement | undefined = $state();
  let more = $state(false);
  const measure = () => (more = !!el && el.scrollHeight - el.clientHeight - el.scrollTop > 32);
  onMount(() => {
    if (!el) return;
    const size = new ResizeObserver(measure);
    size.observe(el);
    const content = new MutationObserver(measure);
    content.observe(el, { childList: true, subtree: true, characterData: true });
    const root = el;
    root.addEventListener('load', measure, true); // a picture inside arrived
    measure();
    return () => {
      size.disconnect();
      content.disconnect();
      root.removeEventListener('load', measure, true);
    };
  });
</script>

<div class={cx('relative flex min-h-0 flex-col', className)}>
  <div bind:this={el} class={cx('pp-scroll min-h-0 flex-1 overflow-y-auto', inner)} data-testid={testId} onscroll={measure}>{@render children?.()}</div>
  {#if more}
    <div class="pointer-events-none absolute inset-x-0 bottom-1 z-10 flex justify-end pr-3">
      <button class="press pointer-events-auto min-h-[44px] rounded-full bg-ink/90 px-5 font-display text-base text-paper shadow-soft" tabindex="-1" data-testid="scroll-more"
        onclick={() => el?.scrollBy({ top: el.clientHeight * 0.8, behavior: 'smooth' })}>More ↓</button>
    </div>
  {/if}
</div>
