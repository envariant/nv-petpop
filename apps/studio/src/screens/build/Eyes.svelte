<script lang="ts">
  import { EYE_PALETTE, label } from '@petpop/core';
  import { Chip, Swatch } from '@petpop/ui-svelte';
  import { useSession } from '../../stores/session.svelte';
  import { useHighlight } from './vocab';
  const s = useSession();
  const hl = useHighlight();
  const eyes = $derived(s.spec!.eyes);
  const names = Object.keys(EYE_PALETTE);
  const set = (patch: Record<string, unknown>) => s.tap('eyes', { ...eyes, ...patch });
</script>

<div>
  <div class="flex flex-wrap items-center gap-2">
    {#each names as n (n)}
      <Swatch hex={EYE_PALETTE[n].hex} label="{label(n)} eyes" testId="swatch-eyes-{n}" selected={eyes.colour === n}
        highlight={eyes.colour === n && hl('eyes')} onclick={() => set({ colour: n, hex: EYE_PALETTE[n].hex })} />
    {/each}
    <Chip testId="toggle-heterochromia" selected={eyes.heterochromia}
      onclick={() => set({ heterochromia: !eyes.heterochromia, second_colour: eyes.second_colour ?? 'blue', second_hex: eyes.second_hex ?? EYE_PALETTE.blue.hex })}>Odd eyes</Chip>
  </div>
  {#if eyes.heterochromia}
    <div class="mt-3 flex flex-wrap items-center gap-2">
      <span class="text-base text-muted">Second eye</span>
      {#each names as n (n)}
        <Swatch size="2.5rem" hex={EYE_PALETTE[n].hex} label="Second eye {label(n)}" selected={eyes.second_colour === n}
          onclick={() => set({ second_colour: n, second_hex: EYE_PALETTE[n].hex })} />
      {/each}
    </div>
  {/if}
</div>
