import { defineConfig } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';

// The app on :5176 with hot reload; its API (server/body_editor.py) on :8766, proxied. `npm run dev` starts both.
const api = process.env.BODY_EDITOR_API ?? 'http://127.0.0.1:8766';

export default defineConfig({
  plugins: [svelte()],
  server: { port: 5176, host: '127.0.0.1', strictPort: true, proxy: { '/api': api } },
  preview: { port: 7176, host: '127.0.0.1', proxy: { '/api': api } },
  build: { outDir: 'dist', emptyOutDir: true },
  test: { environment: 'node', include: ['src/**/*.test.ts'] },
} as never);
