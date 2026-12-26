<script lang="ts">
  // The top bar: the areas, the manual-task count, the signed-in user, the queue and sign out. On a narrow screen the
  // account links wrap to a second row and the areas scroll sideways.
  import { cx } from '@petpop/ui-svelte';
  import { usePoll } from '../composables.svelte';
  import { useCurate } from '../stores/curate.svelte';
  import { useManual } from '../stores/manual.svelte';
  import { useSession, type Screen } from '../stores/session.svelte';
  let { onqueue }: { onqueue?: () => void } = $props();
  const s = useSession();
  const m = useManual();
  const c = useCurate();
  const go = (to: Screen) => to !== s.screen && c.guard(() => s.go(to));
  // the one-off figurine that is running or finished, from any screen but its own
  const figure = $derived(s.jobId && s.screen !== 'generating' && s.screen !== 'result' ? (s.job?.pet_name ?? s.spec?.pet_name ?? 'Figurine') : null);
  usePoll(() => m.load(), 15000);
  const AREAS: { screen: Screen; title: string }[] = [
    { screen: 'generate', title: 'Generate' },
    { screen: 'review', title: 'Review' },
    { screen: 'library', title: 'Library' },
    { screen: 'parts', title: 'Parts' },
    { screen: 'releases', title: 'Releases' },
    { screen: 'manual', title: 'Manual' },
  ];
</script>

<header class="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-1 border-b-2 border-line bg-paper px-4 py-3 text-base text-muted md:gap-x-6 md:px-8 md:text-lg" data-testid="studio-bar">
  <button class="hit shrink-0 font-display text-xl text-ink md:text-2xl" data-testid="home" onclick={() => go('generate')}>
    Pet<span class="text-accent">Pop</span> Studio
  </button>
  <nav class="no-scrollbar flex min-w-0 items-center gap-1 overflow-x-auto md:gap-2">
    {#each AREAS as a (a.screen)}
      <button data-testid="nav-{a.screen}"
        class={cx('hit rounded-full px-3 py-1', s.screen === a.screen && 'bg-card font-semibold text-ink shadow-soft')} onclick={() => go(a.screen)}>
        {a.title}
        {#if a.screen === 'manual' && m.pending > 0}<span class="ml-1 rounded-full bg-accent2 px-2 text-sm text-white" data-testid="manual-pending">{m.pending}</span>{/if}
      </button>
    {/each}
  </nav>
  <div class="ml-auto flex shrink-0 items-center gap-4">
    {#if figure}
      <button class="hit max-w-[14rem] truncate rounded-full bg-card px-3 py-1 font-semibold text-ink shadow-soft" data-testid="open-figurine"
        onclick={() => c.guard(() => s.openJob(s.jobId!))}>Back to {figure} ›</button>
    {/if}
    <span data-testid="studio-user">{s.user?.username} ({s.user?.role})</span>
    <button class="hit underline" data-testid="open-queue" onclick={() => onqueue?.()}>Queue</button>
    <button class="hit underline" data-testid="logout" onclick={() => c.guard(() => s.logout())}>Sign out</button>
  </div>
</header>
