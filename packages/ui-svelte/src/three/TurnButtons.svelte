<script lang="ts">
  // Turn the figure a quarter while taps paint it: its sides and its back are one or two taps away.
  let { onturn }: { onturn: (radians: number) => void } = $props();
  const SIDES = [
    { id: 'turn-left', label: 'Turn the figure left', icon: '⟲', by: Math.PI / 2, at: 'left-3' },
    { id: 'turn-right', label: 'Turn the figure right', icon: '⟳', by: -Math.PI / 2, at: 'right-3' },
  ];
</script>

{#each SIDES as b (b.id)}
  <button aria-label={b.label} title={b.label} data-testid={b.id} class="press hit absolute bottom-3 {b.at} rounded-full bg-card font-display text-3xl text-ink shadow-soft"
    onpointerdown={(e) => e.stopPropagation()} onclick={() => onturn(b.by)}>{b.icon}</button>
{/each}
