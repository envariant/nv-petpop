<script lang="ts">
  // A marking's colour now; a tap shows or hides the colours to choose from.
  let { hex, name, open, testId, onclick }: { hex: string; name: string; open: boolean; testId: string; onclick: () => void } = $props();
</script>

<button class="press hit flex shrink-0 items-center gap-2 rounded-full border-4 border-line bg-paper py-1 pl-1.5 pr-3 font-display text-base" aria-expanded={open}
  aria-label="{name} colour" data-testid={testId} {onclick}>
  <span class="h-7 w-7 rounded-full border-2 border-card shadow-soft" style:background={hex}></span>{open ? '▴' : '▾'}
</button>
