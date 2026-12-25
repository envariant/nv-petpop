import { defineConfig } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';
import { fileURLToPath, URL } from 'node:url';

const apiTarget = process.env.VITE_API_TARGET ?? 'http://127.0.0.1:8000';

export default defineConfig({
  base: '/studio/',
  plugins: [svelte()],
  // Studio is a desk app for staff: always app mode (system keyboard, normal type scale), whatever a kiosk on the
  // same origin remembered.
  define: { 'import.meta.env.VITE_MODE_LOCK': JSON.stringify('app') },
  resolve: {
    dedupe: ['svelte', 'three'],
    alias: {
      '@data': fileURLToPath(new URL('../../data', import.meta.url)),
      '@fixtures': fileURLToPath(new URL('../../fixtures', import.meta.url)),
      '@mockscripts': fileURLToPath(new URL('../../mock-server/scripts', import.meta.url)),
      '@assets': fileURLToPath(new URL('../../assets', import.meta.url)),
    },
  },
  server: {
    port: 5174,
    host: '127.0.0.1',
    fs: { allow: ['../..'] },
    proxy: { '/api': { target: apiTarget, ws: true, changeOrigin: false } },
  },
  preview: { port: 7174, host: '127.0.0.1', proxy: { '/api': { target: apiTarget, ws: true } } },
  build: { outDir: 'dist', chunkSizeWarningLimit: 2000 },
  test: { environment: 'node', include: ['src/**/*.test.ts'] },
} as never);
