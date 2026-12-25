<script lang="ts">
  import { label, nearestPalette } from '@petpop/core';
  import { Chip, PRow, Swatch } from '@petpop/ui-svelte';
  import { useSession } from '../../stores/session.svelte';
  import { ACC, ACC_COLOURS, ACC_ICON, useHighlight } from './vocab';
  const s = useSession();
  const hl = useHighlight();
  const list = $derived(s.spec?.accessories ?? []);
  const has = (t: string) => list.some((a) => a.type === t);
  function toggle(t: (typeof ACC)[number]) {
    s.tap('accessories', has(t) ? list.filter((a) => a.type !== t)
      : [...list, { type: t, colour_hex: ACC_COLOURS[0], colour_name: nearestPalette(ACC_COLOURS[0]), ...(t === 'collar' ? { tag: true } : {}) }]);
  }
  const recolour = (t: string, hex: string) => s.tap('accessories', list.map((a) => (a.type === t ? { ...a, colour_hex: hex, colour_name: nearestPalette(hex) } : a)));
</script>

<div class="flex flex-col gap-3">
  <PRow>
    {#each ACC as t (t)}<Chip testId="chip-acc-{t}" selected={has(t)} highlight={has(t) && hl('accessories')} onclick={() => toggle(t)}>{ACC_ICON[t]} {label(t)}</Chip>{/each}
  </PRow>
  {#each list as a (a.type)}
    <div class="flex flex-wrap items-center gap-2">
      <span class="w-24 font-display text-lg">{label(a.type)}</span>
      {#each ACC_COLOURS as hex (hex)}
        <Swatch size="2.25rem" {hex} label="{a.type} {hex}" selected={a.colour_hex === hex} onclick={() => recolour(a.type, hex)} />
      {/each}
    </div>
  {/each}
</div>
