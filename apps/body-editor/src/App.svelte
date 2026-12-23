<script lang="ts">
  import { onMount } from 'svelte';
  import { editor } from './lib/editor.svelte';
  import Login from './components/Login.svelte';
  import Sidebar from './components/Sidebar.svelte';
  import Stage from './components/Stage.svelte';
  import Params from './components/Params.svelte';
  import Review from './components/Review.svelte';
  import Versions from './components/Versions.svelte';

  onMount(() => void editor.boot());

  const b = $derived(editor.breed);
  const facts = $derived(
    b
      ? `${b.height_cm.toFixed(0)} cm at the withers, ${b.weight_kg.toFixed(0)} kg · head ${b.head_scale.toFixed(2)} × a Labrador's` +
          (b.measured ? '' : ' · no side-view photo: started from similar breeds')
      : '',
  );

  function keys(e: KeyboardEvent) {
    // keys are for typing while a text field, a slider or a list has focus; a ticked checkbox or a button does not hold them
    const t = document.activeElement;
    const typing = t instanceof HTMLTextAreaElement || t instanceof HTMLSelectElement ||
      (t instanceof HTMLInputElement && t.type !== 'checkbox');
    if (!editor.signedIn || typing || e.metaKey || e.ctrlKey || e.altKey) return;
    if (['j', 'ArrowDown', 'ArrowRight'].includes(e.key)) editor.step(1);
    else if (['k', 'ArrowUp', 'ArrowLeft'].includes(e.key)) editor.step(-1);
    else return;
    e.preventDefault();
  }
  function hash() {
    const id = decodeURIComponent(location.hash.slice(1));
    if (editor.signedIn && editor.byId[id] && id !== editor.cur) editor.open(id);
  }
</script>

<svelte:window onkeydown={keys} onhashchange={hash} onbeforeunload={() => void editor.flush()} />
<svelte:head><title>{b ? `${b.label} · ` : ''}Breed bodies</title></svelte:head>

{#if editor.signedIn === false}
  <Login />
{:else if editor.signedIn && b && editor.shape}
  <div class="grid h-screen grid-cols-[270px_minmax(0,1fr)_380px]">
    <Sidebar />
    <main class="flex min-h-0 min-w-0 flex-col">
      <div class="flex items-baseline gap-3.5 px-5 pb-2 pt-3.5">
        <h2 class="whitespace-nowrap text-[26px] font-bold">{b.n}. {b.label}</h2>
        <span class="min-w-0 flex-1 truncate text-muted" title={facts}>{facts}</span>
        <button class="btn flex-none" onclick={() => editor.step(-1)}>‹ Previous</button>
        <button class="btn flex-none" onclick={() => editor.step(1)}>Next ›</button>
      </div>
      <div class="flex flex-wrap items-center gap-1.5 px-5 pb-2">
        <label class="mr-2.5 inline-flex cursor-pointer items-center gap-1.5"><input type="checkbox" bind:checked={editor.show.joints} /> Handles</label>
        <label class="mr-2.5 inline-flex cursor-pointer items-center gap-1.5"><input type="checkbox" bind:checked={editor.show.start} /> Starting shape</label>
        <label class="mr-2.5 inline-flex cursor-pointer items-center gap-1.5"><input type="checkbox" bind:checked={editor.show.ghosts} /> Smallest and largest breeds</label>
        <span class="text-xs text-muted">Grid lines every 10 cm. Drag the blue points to reshape; hover one to see what it sets. Press and hold the tail or a leg for more.</span>
      </div>
      <Stage />
      <div class="px-5 pb-2.5 text-xs text-faint">J / K or the arrow keys: next and previous breed.</div>
    </main>
    <section class="flex min-h-0 flex-col border-l border-line">
      {#key editor.cur}<Params />{/key}
      <Review />
      <Versions />
    </section>
  </div>
{:else}
  <div class="grid h-screen place-items-center text-muted">{editor.message || 'Loading…'}</div>
{/if}
