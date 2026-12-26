<script lang="ts">
  // The part library: each breed's kit of parts. Upload labelled GLBs (<breed>__<kind>[__<variant>].glb,
  // docs/PARTS.md); Studio guesses every joint; open a breed to rig it in the workbench and commit it.
  import { onMount } from 'svelte';
  import { PButton, PTitle, cx } from '@petpop/ui-svelte';
  import { onChange } from '../composables.svelte';
  import { useParts } from '../stores/parts.svelte';
  import { useSession } from '../stores/session.svelte';
  import Notice from '../components/Notice.svelte';
  import Page from '../components/Page.svelte';
  const ps = useParts();
  const s = useSession();
  let input: HTMLInputElement | undefined = $state();
  const KINDS = ['head', 'torso', 'front_leg', 'hind_leg', 'tail'] as const;
  const SPECIES = ['dog', 'cat'] as const;
  onMount(() => void ps.loadKits());
  onChange(() => ps.species, () => ps.loadKits());
  async function upload(e: Event) {
    const files = Array.from((e.target as HTMLInputElement).files ?? []);
    if (files.length) await ps.upload(files);
    if (input) input.value = '';
  }
  async function open(breedId: string) {
    if (await ps.open(breedId)) s.go('rigging');
  }
</script>

<Page testId="parts" wide>
  <PTitle sub="Each breed is a kit of five parts rigged at joints. Upload labelled GLBs or OBJs, then open a breed to place its joints and poses, and commit it.">Parts</PTitle>
  <Notice error={ps.error} notice={ps.notice} prefix="parts" />
  <div class="mb-6 flex flex-wrap items-center gap-3">
    {#each SPECIES as sp (sp)}
      <button data-testid="parts-species-{sp}"
        class={cx('hit rounded-full border-4 px-4 py-1.5 font-display', ps.species === sp ? 'border-accent bg-accent text-on-accent' : 'border-line bg-card')}
        onclick={() => (ps.species = sp)}>{sp === 'dog' ? 'Dogs' : 'Cats'}</button>
    {/each}
    <label class="ml-auto flex cursor-pointer items-center gap-2 text-base" title="Each part exported on its own comes at its own scale: fit it to the breed's size guess. Turn off for parts split from one figure.">
      <input bind:checked={ps.scale} type="checkbox" class="h-5 w-5" data-testid="parts-scale" />
      Scale to size guess
    </label>
    <label class="press hit cursor-pointer rounded-tile bg-accent px-5 py-2.5 font-display text-lg font-semibold text-on-accent shadow-soft">
      {ps.busy ? 'Uploading…' : 'Upload parts'}
      <input bind:this={input} type="file" accept=".glb,.obj,.mtl,.png,.jpg,.jpeg" multiple class="hidden" data-testid="parts-upload" onchange={upload} />
    </label>
  </div>
  <p class="mb-4 text-sm text-muted md:text-base">Name files <code>&lt;breed&gt;__&lt;kind&gt;[__&lt;variant&gt;].glb</code> (or <code>.obj</code> with its <code>.mtl</code> and textures in the same upload, quads welcome: Blender composes from the original), kind one of head, torso, front_leg (or fore_leg), hind_leg, hind_leg_sitting, tail; breed <code>shared</code> for the shared library of torsos, legs and tails every breed draws on, a head per breed; +Y up, the pet facing +Z. Each part is fitted to its size guess unless you turn that off. Marking and pattern masks: <code>&lt;template&gt;__&lt;name&gt;.png</code>, e.g. <code>dog-torso-1__white_chest.png</code> (docs/PARTS.md).</p>
  {#if !ps.kits.length}<p class="text-base text-muted" data-testid="parts-empty">No kits yet.</p>{/if}
  <div class="grid gap-3 md:grid-cols-2 xl:grid-cols-3" data-testid="parts-kits">
    {#each ps.kits as k (k.breed_id)}
      <div class="flex flex-col gap-2 rounded-tile bg-card p-4 shadow-soft" data-testid="kit-{k.breed_id}">
        <div class="flex items-center justify-between gap-2">
          <b class="font-display text-xl">{k.breed_label}</b>
          <span class={['rounded-full px-3 py-0.5 text-sm', k.version && !k.dirty ? 'bg-ink text-white' : 'bg-line']}>
            {k.version ? `v${k.version}${k.dirty ? ' + edits' : ''}` : 'not committed'}
          </span>
        </div>
        <div class="flex flex-wrap gap-1 text-sm">
          {#each KINDS as kind (kind)}
            <span class={['rounded-full px-2 py-0.5', k.kinds.includes(kind) ? 'bg-accent/20' : 'bg-line text-muted line-through']}>{kind.replace('_', ' ')}</span>
          {/each}
        </div>
        <span class="text-sm text-muted">{k.parts} parts · {k.problems ? `${k.problems} to fix before commit` : 'ready to commit'}</span>
        <PButton variant="soft" testId="open-kit-{k.breed_id}" onclick={() => open(k.breed_id)}>Rig ›</PButton>
      </div>
    {/each}
  </div>
</Page>
