<script lang="ts">
  import { editor } from '../lib/editor.svelte';

  let name = $state('');
  let password = $state('');
  let busy = $state(false);

  async function submit(e: SubmitEvent) {
    e.preventDefault();
    busy = true;
    if (await editor.login(name.trim(), password)) password = '';
    busy = false;
  }
</script>

<div class="fixed inset-0 z-10 grid place-items-center bg-paper">
  <form class="grid w-[300px] gap-2" onsubmit={submit}>
    <h1 class="mb-1.5 text-[26px] font-bold">Breed bodies</h1>
    <label class="text-xs text-muted" for="login-name">Name</label>
    <!-- svelte-ignore a11y_autofocus -->
    <input class="field" id="login-name" type="text" autocomplete="username" required autofocus bind:value={name} />
    <label class="text-xs text-muted" for="login-pass">Password</label>
    <input class="field" id="login-pass" type="password" autocomplete="current-password" required bind:value={password} />
    <button class="btn mt-1.5 font-bold" type="submit" disabled={busy}>Sign in</button>
    <div class="min-h-[18px] text-[13px] text-dog-ear" role="alert">{editor.loginError}</div>
  </form>
</div>
