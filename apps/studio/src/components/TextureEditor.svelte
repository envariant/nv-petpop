<script lang="ts">
  // A breed's default texture configuration, edited in the workbench: up to three colours (each a swatch
  // and a name), the pattern, and the markings (names the per-part masks are made for: blaze, socks, ...). Every change
  // is saved as it is made; the kit then has changes to commit. Edits go to a working copy at once and are sent one save
  // at a time in order, so quick edits never overwrite each other and each is a step of its own to undo. With `regions` (a bust) the
  // colours are named for the head's regions and the pattern and markings stay as the region masks set them.
  import { untrack } from 'svelte';
  import type { PartKit } from '@petpop/core';
  import { Chip, PButton, PRow } from '@petpop/ui-svelte';
  import { useParts } from '../stores/parts.svelte';
  import LazyInput from './LazyInput.svelte';
  import { MARKINGS, PATTERNS, slug, words } from '../texture';

  type Texture = NonNullable<PartKit['texture']>;
  type Colour = Texture['base'];
  let { regions }: { regions?: boolean } = $props();
  const ps = useParts();
  const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
  let t = $state<Texture | null>(clone(untrack(() => ps.kit?.texture ?? null)));
  let saving = false;
  let queue: Texture[] = [];
  // the server's, unless edits are on their way
  $effect.pre(() => {
    const now = $state.snapshot(ps.kit?.texture) as Texture | null | undefined;
    untrack(() => {
      if (!saving && !queue.length) t = clone(now ?? null);
    });
  });
  async function flush() {
    if (saving) return;
    saving = true;
    try {
      while (queue.length) await ps.setTexture(queue.shift()!);
    } finally {
      saving = false;
    }
  }
  type Which = 'base' | 'secondary' | 'tertiary';
  const SLOTS = $derived((regions
    ? [['base', 'Coat (A)'], ['secondary', 'Markings (B)'], ['tertiary', 'Third (C)']]
    : [['base', 'Colour A'], ['secondary', 'Colour B'], ['tertiary', 'Colour C']]) as readonly (readonly [Which, string])[]);
  let newMarking = $state('');

  function save(next: Partial<Texture>) {
    if (!t) return;
    t = { ...t, ...next } as Texture;
    queue.push(clone(t));
    void flush();
  }
  function setColour(which: Which, part: 'hex' | 'name', raw: string) {
    const now = (t?.[which] ?? { hex: '#ffffff' }) as Colour;
    const value = part === 'hex' ? raw.toUpperCase() : raw.trim() || null;
    save({ [which]: { ...now, [part]: value } });
  }
  // a colour picker fires input as it moves and change when it closes (not in every browser): save once it settles
  let pending: ReturnType<typeof setTimeout> | null = null;
  function pickColour(which: Which, raw: string) {
    if (pending) clearTimeout(pending);
    pending = setTimeout(() => {
      pending = null;
      if (t?.[which]?.hex?.toUpperCase() !== raw.toUpperCase()) setColour(which, 'hex', raw);
    }, 300);
  }
  function dropColour(which: 'secondary' | 'tertiary') {
    save(which === 'secondary' && t?.tertiary ? { secondary: t.tertiary, tertiary: null } : { [which]: null });
  }
  function addMarking(raw: string) {
    const m = slug(raw);
    if (m && t && !t.markings?.includes(m)) save({ markings: [...(t.markings ?? []), m] });
    newMarking = '';
  }
  function dropMarking(m: string) {
    save({ markings: (t?.markings ?? []).filter((x) => x !== m) });
  }
  function start() {
    t = regions ? ps.regionTexture(null) : { base: { name: null, hex: '#C8763A' }, secondary: null, tertiary: null, pattern: 'solid', markings: [], colours: {}, sizes: {} };
    save({});
  }
  const patterns = $derived([...new Set([...PATTERNS, ...(t?.pattern ? [t.pattern] : [])])]);
  const unused = $derived(MARKINGS.filter((m) => !(t?.markings ?? []).includes(m)));
  const shown = (which: Which) => which === 'base' || !!t?.[which];
</script>

<div data-testid="texture-editor">
  {#if !t}
    <PButton variant="soft" testId="texture-start" onclick={start}>
      Give this breed a default texture
    </PButton>
  {:else}
    {#each SLOTS as [which, title] (which)}
      <div class="mb-1 flex items-center gap-2 text-sm">
        {#if shown(which)}
          <span class="w-20 text-muted">{title}</span>
          <input type="color" value={t[which]!.hex} class="h-8 w-10 cursor-pointer rounded border-2 border-line bg-paper" data-testid="texture-{which}-hex"
            oninput={(e) => pickColour(which, e.currentTarget.value)} onchange={(e) => pickColour(which, e.currentTarget.value)} />
          <LazyInput value={t[which]!.name ?? ''} placeholder="name (e.g. red)" class="w-32 min-w-0 rounded-lg border-2 border-line bg-paper px-2 py-1" data-testid="texture-{which}-name"
            oncommit={(v) => setColour(which, 'name', v)} />
          <span class="font-mono text-xs text-muted">{t[which]!.hex}</span>
          {#if which !== 'base'}<button class="underline" data-testid="texture-{which}-remove" onclick={() => dropColour(which)}>remove</button>{/if}
        {/if}
      </div>
    {/each}
    {#if !t.secondary}
      <button class="mb-1 text-sm underline" data-testid="texture-secondary-add" onclick={() => setColour('secondary', 'hex', '#F4EFE6')}>add colour B</button>
    {:else if !t.tertiary}
      <button class="mb-1 text-sm underline" data-testid="texture-tertiary-add" onclick={() => setColour('tertiary', 'hex', '#3B2412')}>add colour C</button>
    {/if}
    {#if !regions}
      <label class="mt-1 flex items-center gap-2 text-sm">
        <span class="w-20 text-muted">Pattern</span>
        <select value={t.pattern ?? ''} class="rounded-lg border-2 border-line bg-paper px-2 py-1" data-testid="texture-pattern"
          onchange={(e) => save({ pattern: e.currentTarget.value || null })}>
          <option value="">none</option>
          {#each patterns as p (p)}<option value={p}>{words(p)}</option>{/each}
        </select>
      </label>
      <div class="mt-2 flex flex-wrap items-center gap-2 text-sm">
        <span class="w-20 text-muted">Markings</span>
        <PRow>
          {#each t.markings ?? [] as mk (mk)}<Chip testId="marking-{mk}" onclick={() => dropMarking(mk)}>{words(mk)} ×</Chip>{/each}
        </PRow>
      </div>
      <div class="ml-[5.5rem] mt-1 flex flex-wrap items-center gap-2 text-sm">
        {#each unused as mk (mk)}<button class="underline" data-testid="marking-add-{mk}" onclick={() => addMarking(mk)}>+ {words(mk)}</button>{/each}
        <input bind:value={newMarking} placeholder="another marking" class="w-36 rounded-lg border-2 border-line bg-paper px-2 py-1" data-testid="marking-new"
          onkeydown={(e) => e.key === 'Enter' && addMarking(newMarking)} />
      </div>
    {/if}
  {/if}
</div>
