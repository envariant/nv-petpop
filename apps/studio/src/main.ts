import { mount } from 'svelte';
import '@petpop/ui-svelte/styles.css';
import { applyMode } from '@petpop/ui-svelte';

async function boot() {
  applyMode();
  if (import.meta.env.VITE_MOCK === '1') {
    const { startMockWorker } = await import('./mocks/browser');
    await startMockWorker();
  }
  const { default: App } = await import('./App.svelte');
  mount(App, { target: document.getElementById('app')! });
}
void boot();
