// The app built once and served with its API from one port: http://127.0.0.1:8766/  (Ctrl-C stops it.)
// Builds when there is no build yet or a source file is newer than it; --build always rebuilds.
// BODY_EDITOR_PORT and BODY_EDITOR_HOST move it (keep the host 127.0.0.1 unless the reviewers are on your network).
import { existsSync, readdirSync, statSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { join, resolve } from 'node:path';
import { APP, python, run, together, SERVER, VITE } from './python.mjs';

function newest(dir) {
  let t = 0;
  for (const e of readdirSync(dir, { withFileTypes: true })) {
    const p = join(dir, e.name);
    t = Math.max(t, e.isDirectory() ? newest(p) : statSync(p).mtimeMs);
  }
  return t;
}
const built = resolve(APP, 'dist/index.html');
const sources = [resolve(APP, 'src'), resolve(APP, '../../packages/body-shape/src')];
const stale = !existsSync(built) || Math.max(...sources.map(newest), statSync(resolve(APP, 'index.html')).mtimeMs) > statSync(built).mtimeMs;
if (stale || process.argv.includes('--build')) {
  console.log('building the app…');
  const r = spawnSync(process.execPath, [VITE, 'build'], { cwd: APP, stdio: 'inherit' });
  if (r.status !== 0) process.exit(r.status ?? 1);
}
const args = [SERVER, 'serve', '--port', process.env.BODY_EDITOR_PORT ?? '8766'];
if (process.env.BODY_EDITOR_HOST) args.push('--host', process.env.BODY_EDITOR_HOST);
together([run(python(), args)]);
