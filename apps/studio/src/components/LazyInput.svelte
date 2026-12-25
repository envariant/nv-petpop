<script lang="ts">
  // A text or number field that keeps what is being typed: the value from the store only replaces it when nothing is
  // being edited, so a save's answer landing mid-typing (another edit's) never wipes the user's text. `oncommit` fires
  // on change (Enter or leaving the field) with what was typed. Other attributes go to the input.
  import type { HTMLInputAttributes } from 'svelte/elements';
  let { value, oncommit, ...rest }: { value: string | number | null | undefined; oncommit?: (value: string) => void } & Omit<HTMLInputAttributes, 'value'> = $props();
  const show = (v: string | number | null | undefined) => (v == null ? '' : String(v));
  let text = $state('');
  let editing = false;
  // the value from the store, before the DOM updates, unless something is being typed
  $effect.pre(() => {
    const v = show(value);
    if (!editing) text = v;
  });
  function changed() {
    editing = false;
    oncommit?.(text);
  }
  function left() {
    editing = false;
    text = show(value);
  }
</script>

<input {...rest} value={text} oninput={(e) => { text = e.currentTarget.value; editing = true; }} onchange={changed} onblur={left} />
