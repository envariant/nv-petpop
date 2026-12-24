<script lang="ts">
  /** What the drawing shows, as icon toggles floating at its top right, and, while zoomed, a button to fit it. */
  import { editor } from '../lib/editor.svelte';

  type Key = 'joints' | 'start' | 'ghosts' | 'refs';
  const TOGGLES: { key: Key; label: string }[] = [
    { key: 'joints', label: 'Handles' },
    { key: 'start', label: 'The starting shape, behind' },
    { key: 'ghosts', label: 'The smallest and largest breeds, behind' },
    { key: 'refs', label: 'Reference photographs, under the drawing' },
  ];
</script>

<div class="pointer-events-auto absolute right-2 top-2 z-[5] flex gap-1">
  {#if editor.zoomed}
    <button
      class="grid h-8 w-8 place-items-center rounded border border-line bg-paper/95 text-muted shadow-[0_2px_8px_rgba(29,31,35,0.08)] hover:border-faint hover:text-ink"
      title="Fit the whole dog (or double-click the drawing)"
      aria-label="Fit the whole dog"
      onclick={() => editor.fit()}
    >
      <svg viewBox="0 0 20 20" class="h-[18px] w-[18px]" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <!-- four corners, drawn in -->
        <path d="M3 7.5V3h4.5M12.5 3H17v4.5M17 12.5V17h-4.5M7.5 17H3v-4.5" />
      </svg>
    </button>
  {/if}
  {#each TOGGLES as t (t.key)}
    <!-- the photographs' toggle is greyed out for a breed with none; turned on, it stays on for the next breed with some -->
    {const none = $derived(t.key === 'refs' && editor.hasRefs(editor.cur) === false)}
    {const on = $derived(editor.show[t.key] && !none)}
    <button
      class="grid h-8 w-8 place-items-center rounded border shadow-[0_2px_8px_rgba(29,31,35,0.08)]
        {none ? 'cursor-not-allowed border-line bg-paper/70 text-faint opacity-50'
          : on ? 'border-ink bg-ink text-paper' : 'border-line bg-paper/95 text-muted hover:border-faint hover:text-ink'}"
      title={none ? 'No reference photographs for this breed' : t.label}
      aria-label={t.label}
      aria-pressed={on}
      disabled={none}
      onclick={() => (editor.show[t.key] = !on)}
    >
      <svg viewBox="0 0 20 20" class="h-[18px] w-[18px]" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        {#if t.key === 'joints'}
          <!-- a handle, and the ways it moves -->
          <circle cx="10" cy="10" r="2.6" />
          <path d="M10 2.5v3M10 14.5v3M2.5 10h3M14.5 10h3M8.4 4.1 10 2.5l1.6 1.6M8.4 15.9 10 17.5l1.6-1.6M4.1 8.4 2.5 10l1.6 1.6M15.9 8.4 17.5 10l-1.6 1.6" />
        {:else if t.key === 'start'}
          <!-- a shape and its earlier self, behind -->
          <rect x="2.5" y="6.5" width="10" height="9" rx="2.5" stroke-dasharray="2 1.6" />
          <rect x="7.5" y="3.5" width="10" height="9" rx="2.5" fill="currentColor" fill-opacity="0.18" />
        {:else if t.key === 'refs'}
          <!-- a photograph: a frame with a hill and a sun -->
          <rect x="2.5" y="3.5" width="15" height="13" rx="1.5" />
          <path d="m2.5 14 4.5-4.5 3.5 3.5 2.5-2.5 4.5 4.5" />
          <circle cx="13.5" cy="7.5" r="1.4" />
        {:else}
          <!-- a small and a large, side by side -->
          <rect x="3" y="11.5" width="5" height="5.5" rx="1.2" />
          <rect x="10.5" y="3" width="6.5" height="14" rx="1.2" />
        {/if}
      </svg>
    </button>
  {/each}
</div>
