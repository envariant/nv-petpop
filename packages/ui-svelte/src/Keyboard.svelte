<script lang="ts">
  // The on-screen keyboard (kiosk mode only): breed search, pet name, contact details, the staff PIN.
  // `value` is bindable; `oninput` hears every change as well, for a parent that keeps the text elsewhere.
  let { value = $bindable(''), maxLength = 500, doneLabel = 'Done', showDone = true, compact = false, capitalize = true, contact = false, oninput, ondone }:
    { value?: string; maxLength?: number; doneLabel?: string; showDone?: boolean; compact?: boolean; capitalize?: boolean; contact?: boolean;
      oninput?: (v: string) => void; ondone?: () => void } = $props();
  // contact details and PINs: digits and an email's symbols, ten keys to every row so each stays wide enough to hit
  const rows = $derived(contact ? ['1234567890', 'qwertyuiop', 'asdfghjkl@', 'zxcvbnm-_+'] : ['qwertyuiop', 'asdfghjkl', 'zxcvbnm']);
  // svelte-ignore state_referenced_locally (the shift state starts from the first value only)
  let shift = $state(capitalize && value.length === 0);
  function set(v: string) {
    value = v;
    oninput?.(v);
  }
  function press(k: string) {
    if (value.length >= maxLength) return;
    set(value + (shift ? k.toUpperCase() : k));
    shift = false;
  }
  const keyClass = 'press hit !min-w-0 flex-1 rounded-xl bg-card font-display text-lg shadow-soft md:text-xl';
  const tests: Record<string, string> = { ' ': 'key-space', ',': 'key-comma', '.': 'key-dot', '@': 'key-at', '+': 'key-plus', '-': 'key-dash', '_': 'key-underscore' };
  const height = $derived(compact ? '2.6rem' : '3rem');
</script>

<div class="select-none rounded-tile bg-line/60 p-2" data-testid="keyboard">
  {#each rows as r, i (i)}
    <div class="mb-2 flex gap-1" style:padding-left="{contact ? 0 : i * 1.2}rem" style:padding-right="{contact ? 0 : i * 1.2}rem">
      {#each r.split('') as k (k)}
        <button data-testid={tests[k] ?? `key-${k}`} class={keyClass} style:height onclick={() => press(k)}>{shift ? k.toUpperCase() : k}</button>
      {/each}
    </div>
  {/each}
  <div class="flex gap-1">
    <button data-testid="key-shift" class={keyClass} style="flex: 1.3; height: 3rem" onclick={() => (shift = !shift)}>⇧</button>
    <button data-testid="key-comma" class={keyClass} style="height: 3rem" onclick={() => press(',')}>,</button>
    <button data-testid="key-space" class={keyClass} style="flex: 4; height: 3rem" onclick={() => press(' ')}>space</button>
    <button data-testid="key-dot" class={keyClass} style="height: 3rem" onclick={() => press('.')}>.</button>
    <button data-testid="key-backspace" class={keyClass} style="flex: 1.5; height: 3rem" onclick={() => set(value.slice(0, -1))}>⌫</button>
    {#if showDone}<button data-testid="key-done" class={keyClass} style="flex: 2; height: 3rem" onclick={() => ondone?.()}>{doneLabel}</button>{/if}
  </div>
</div>
