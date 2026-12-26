<script lang="ts">
  // One-off figurine, step 4: Brief (free text parsed into the same PetSpec; a tapped field is never changed).
  import { StudioApi } from '@petpop/core';
  import { Chip, PButton, PRow, PTitle } from '@petpop/ui-svelte';
  import { useSession } from '../stores/session.svelte';
  import NavBar from '../components/NavBar.svelte';
  import { changedLabels } from './brief';
  const s = useSession();
  let busy = $state(false);
  let failed = $state(false);
  const EXAMPLES = ['loves snacks', 'one ear that flops', 'chunky', 'fluffy tail', 'white socks', 'blue eyes', 'red collar', 'cheeky'];
  const name = $derived((s.spec as { pet_name?: string } | null)?.pet_name || (s.species === 'cat' ? 'your cat' : 'your dog'));
  const changed = $derived(changedLabels(s.highlights));
  const add = (e: string) => s.setBrief((s.briefText ? `${s.briefText.replace(/[ ,]+$/, '')}, ` : '') + e);
  async function read() {
    if (!s.spec || !s.species) return;
    busy = true;
    failed = false;
    try {
      s.applyParse(await StudioApi.parse(s.species, JSON.parse(JSON.stringify(s.spec)), s.briefText, [...s.tapped]));
    } catch {
      failed = true;
    } finally {
      busy = false;
    }
  }
</script>

<div class="flex h-full flex-col">
  <div class="pp-scroll min-h-0 flex-1 overflow-y-auto">
    <div class="mx-auto max-w-4xl px-4 pt-6 md:px-8 md:pt-8">
      <PTitle sub="Anything that makes them them. We'll match it to the swatches.">Tell us about {name}</PTitle>
      <textarea value={s.briefText} rows="3" maxlength="500" placeholder="e.g. a chunky corgi with one floppy ear who loves snacks" data-testid="brief-text"
        class="w-full resize-none rounded-tile border-4 border-line bg-card px-4 py-3 text-lg outline-none focus:border-accent md:text-xl"
        oninput={(e) => s.setBrief(e.currentTarget.value)}></textarea>
      <div class="my-4"><PRow>
        {#each EXAMPLES as e (e)}<Chip testId="example-{e}" onclick={() => add(e)}>+ {e}</Chip>{/each}
      </PRow></div>
      <div class="mb-4 flex flex-wrap items-center gap-4">
        <PButton variant="soft" disabled={busy || !s.briefText.trim()} testId="brief-apply" onclick={read}>{busy ? 'Reading…' : 'Use my words'}</PButton>
        <div class="text-base md:text-lg" data-testid="brief-result" aria-live="polite">
          {#if failed || s.parse?.flavour_only}<span class="text-muted">We'll use your words for flavour only.</span>{/if}
          {#if s.parse && !s.parse.flavour_only && changed.length}<span>Updated: <b>{changed.join(', ')}</b></span>{/if}
          {#if s.parse?.blocked}<span class="block text-muted">Some words were skipped.</span>{/if}
        </div>
      </div>
      {#if s.parse && changed.length}
        <button class="mb-4 text-lg font-semibold text-ink underline" data-testid="brief-review" onclick={() => s.go('build')}>See the changes on the swatches</button>
      {/if}
    </div>
  </div>
  <NavBar back={() => s.go('build')} next={() => s.go('name')} nextLabel={s.briefText.trim() && !s.parse ? 'Skip' : 'Next'} />
</div>
