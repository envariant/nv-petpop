<script lang="ts">
  // A text field that fits the mode: the system keyboard in the app, a display over the on-screen keyboard on a kiosk.
  // `value` is bindable; `oninput` hears every change as well, for a parent that keeps the text elsewhere.
  // `showDone` off: the screen has its own button for the next step (Enter still sends `ondone` in the app).
  // `class` is added after the root's own classes (layout from the parent).
  import { cx, isKiosk } from './mode';
  import Keyboard from './Keyboard.svelte';
  import TextDisplay from './TextDisplay.svelte';
  let { value = $bindable(''), placeholder, testId, maxLength = 500, doneLabel = 'Done', showDone = true, keyboard = true, compact = false, capitalize = true, contact = false,
    inputType = 'text', mask = false, oninput, ondone, onfocus, class: className }:
    { value?: string; placeholder: string; testId?: string; maxLength?: number; doneLabel?: string; showDone?: boolean; keyboard?: boolean; compact?: boolean; capitalize?: boolean;
      contact?: boolean; inputType?: string; mask?: boolean; oninput?: (v: string) => void; ondone?: () => void; onfocus?: () => void; class?: string } = $props();
  function set(v: string) {
    value = v;
    oninput?.(v);
  }
</script>

{#if isKiosk}
  <div class={cx('flex flex-col gap-3', className)}>
    <button class="text-left" data-testid={testId ? `${testId}-field` : undefined} onclick={() => onfocus?.()}>
      <TextDisplay value={mask ? value.replace(/./g, '•') : value} {placeholder} {testId} />
    </button>
    {#if keyboard}
      <Keyboard {value} {maxLength} {doneLabel} {showDone} {compact} {capitalize} {contact} oninput={set} ondone={() => ondone?.()} />
    {/if}
  </div>
{:else}
  <form class={cx('flex flex-col gap-3 sm:flex-row', className)} onsubmit={(e) => { e.preventDefault(); ondone?.(); }}>
    <input
      {value} type={mask ? 'password' : inputType} {placeholder} maxlength={maxLength} data-testid={testId}
      autocapitalize={capitalize ? 'words' : 'none'} autocomplete="off"
      class="min-w-0 flex-1 rounded-tile border-4 border-line bg-card px-4 py-3 text-lg text-ink outline-none focus:border-accent md:text-xl"
      oninput={(e) => set(e.currentTarget.value)} onfocus={() => onfocus?.()}
    />
    {#if keyboard && showDone}
      <button type="submit" data-testid="key-done" class="press hit rounded-tile bg-accent px-6 py-3 font-display text-lg font-semibold text-on-accent shadow-soft md:text-xl">{doneLabel}</button>
    {/if}
  </form>
{/if}
