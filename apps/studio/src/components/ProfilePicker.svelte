<script lang="ts">
  // "Run on", "Pipeline" and "Quality": the GenAI profile a new job or batch uses (what the
  // server offers: PETPOP_STUDIO_PROFILES, led by the default GENAI_PROFILE), the profile's pipeline and its quality
  // switches, with the API credits a figurine costs where the provider prices by credit. A profile missing a key is
  // listed but not selectable.
  import { onMount } from 'svelte';
  import { Chip, PRow, PSection } from '@petpop/ui-svelte';
  import { useProfiles } from '../stores/profiles.svelte';
  const s = useProfiles();
  onMount(() => {
    if (!s.offered) void s.load();
  });
  const TITLES: Record<string, string> = {
    mock: 'Mock (no GenAI)', 'tripo-manual': 'Tripo, by hand', tripo: 'Tripo API', 'mac-m4pro': 'Mac GenAI host', 'nvidia-24gb': 'NVIDIA GenAI host',
  };
  const pipeNote = $derived(s.current?.pipelines.find((x) => x.name === s.pipeline)?.note);
</script>

{#if s.offered}
  <div data-testid="profile-picker">
    <PSection title="Run on">
      <PRow>
        {#each s.offered.items as x (x.name)}
          <Chip selected={s.choice === x.name} testId="profile-{x.name}" onclick={() => x.ready && s.choose(x.name)}>
            {TITLES[x.name] ?? x.name}{x.name === s.offered.default ? ' (default)' : ''}{!x.ready ? ` · needs ${x.missing.join(', ')}` : ''}
          </Chip>
        {/each}
      </PRow>
      {#if s.current}<p class="mt-2 text-base text-muted" data-testid="profile-description">{s.current.description}</p>{/if}
    </PSection>
    {#if s.current && s.current.pipelines.length}
      <PSection title="Pipeline" testId="pipeline-picker">
        <PRow>
          {#each s.current.pipelines as x (x.name)}
            <Chip selected={s.pipeline === x.name} testId="pipeline-{x.name}" onclick={() => s.choosePipeline(x.name)}>
              {x.title}{x.credits != null ? ` · ${x.credits} cr` : ''}
            </Chip>
          {/each}
        </PRow>
        {#if pipeNote}<p class="mt-2 text-base text-muted" data-testid="pipeline-note">{pipeNote}</p>{/if}
      </PSection>
    {/if}
    {#if s.current && s.current.options.length}
      <PSection title="Quality" testId="option-picker">
        <PRow>
          {#each s.current.options as o (o.name)}
            <Chip selected={!!s.options[o.name]} testId="option-{o.name}" onclick={() => s.toggle(o.name)}>
              {o.title}{o.credits ? ` +${o.credits} cr` : ''}
            </Chip>
          {/each}
        </PRow>
        <ul class="mt-2 text-sm text-muted md:text-base">
          {#each s.current.options as o (o.name)}{#if o.note}<li>{o.title}: {o.note}</li>{/if}{/each}
        </ul>
      </PSection>
    {/if}
    {#if s.estimate != null}
      <p class="mb-6 text-base md:text-lg" data-testid="credit-estimate">
        About <b>{s.estimate}</b> API credits (${(s.estimate / 100).toFixed(2)}) per figurine{s.current?.name.endsWith('-manual') ? '; by hand you spend Tripo Studio credits instead' : ''}
      </p>
    {/if}
  </div>
{/if}
