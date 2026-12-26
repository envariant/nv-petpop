<script lang="ts">
  // Staff sign-in (BRIEF Section 17): local accounts with the roles operator, curator and admin.
  import { PTitle } from '@petpop/ui-svelte';
  import { useSession } from '../stores/session.svelte';
  const s = useSession();
  let username = $state('');
  let password = $state('');
  let busy = $state(false);
  async function submit(e: SubmitEvent) {
    e.preventDefault();
    busy = true;
    try {
      await s.login(username.trim(), password);
    } finally {
      busy = false;
    }
  }
  const field = 'w-full rounded-tile border-4 border-line bg-card px-4 py-3 text-lg outline-none focus:border-accent md:text-xl';
</script>

<div class="flex h-full items-center justify-center overflow-y-auto px-4">
  <form class="flex w-full max-w-md flex-col gap-4" data-testid="login" onsubmit={submit}>
    <div class="font-display text-5xl font-semibold tracking-tight">Pet<span class="text-accent">Pop</span> Studio</div>
    <PTitle sub="Staff only: generate, curate and publish library content.">Sign in</PTitle>
    <input bind:value={username} class={field} placeholder="Username" autocomplete="username" data-testid="login-username" />
    <input bind:value={password} class={field} placeholder="Password" type="password" autocomplete="current-password" data-testid="login-password" />
    {#if s.loginError}<p class="text-lg font-semibold text-danger" data-testid="login-error">{s.loginError}</p>{/if}
    <button type="submit" disabled={busy || !username.trim() || !password} data-testid="login-submit"
      class="press hit rounded-tile bg-accent px-6 py-3 font-display text-xl font-semibold text-on-accent shadow-soft disabled:opacity-40">
      {busy ? 'Signing in…' : 'Sign in'}
    </button>
  </form>
</div>
