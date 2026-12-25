<script lang="ts">
  // Curation: releases (Contract 1). Only an admin publishes one; kiosks load it and switch atomically.
  import { onMount } from 'svelte';
  import { PButton, PTitle } from '@petpop/ui-svelte';
  import { useCurate } from '../stores/curate.svelte';
  import { useSession } from '../stores/session.svelte';
  import Notice from '../components/Notice.svelte';
  import Page from '../components/Page.svelte';
  import SpeciesChips from '../components/SpeciesChips.svelte';
  const c = useCurate();
  const s = useSession();
  onMount(() => void c.loadReleases());
</script>

<Page testId="releases">
  <PTitle sub="A release packs the latest published version of every family, part, accessory and pattern into a signed bundle. Kiosks load it and switch atomically.">Releases</PTitle>
  <Notice error={c.error} notice={c.notice} />
  <SpeciesChips />
  <PButton class="my-4" disabled={c.busy || s.user?.role !== 'admin'} testId="create-release" onclick={() => c.release()}>
    {s.user?.role === 'admin' ? `Publish a ${c.species} release` : 'Publishing a release needs the admin role'}
  </PButton>
  {#each c.releases as r (r.release_version)}
    <div class="mb-2 flex flex-wrap items-center justify-between gap-2 rounded-tile bg-card p-4 text-base shadow-soft md:text-lg" data-testid="release-{r.release_version}">
      <span><b>{r.release_version}</b> · {r.counts.families} families · {r.counts.region_deltas} parts · {r.counts.shell_parts} accessories · {r.counts.pattern_layers} patterns · by {r.created_by}</span>
      {#if r.url}<a class="underline" href={r.url} download>Download</a>{/if}
    </div>
  {/each}
</Page>
