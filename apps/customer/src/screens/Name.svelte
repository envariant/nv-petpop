<script lang="ts">
  import { PButton, PTitle, TextEntry } from '@petpop/ui-svelte';
  import { useDesign } from '../stores/design.svelte';
  import { useSession } from '../stores/session.svelte';
  const s = useSession();
  const d = useDesign();
  // the name lives in the design (setName trims it to the base's 24 characters)
  const name = $derived(d.active?.pet_name ?? '');
  let missing = $state(false);
  function next() {
    missing = !name.trim();
    if (!missing) s.go('contact'); // checkout: how we reach the customer
  }
</script>

{#if d.active}
  <div class="mx-auto flex h-full max-w-3xl flex-col px-4 pb-4 pt-2 md:px-8" data-testid="name">
    <PTitle sub="It goes on the base of your figurine.">What's their name?</PTitle>
    <TextEntry value={name} oninput={(v) => { d.setName(v); missing = false; }} placeholder="Biscuit" testId="pet-name" maxLength={24} doneLabel="Next ›" class="landscape:md:mt-4" ondone={next} />
    {#if missing}<p class="mt-3 text-lg font-semibold text-danger" role="alert" data-testid="name-missing">Type their name first, then tap Next.</p>{/if}
    <PButton variant="ghost" class="mt-auto self-start" testId="name-back" onclick={() => s.go('design')}>‹ Back to design</PButton>
  </div>
{/if}
