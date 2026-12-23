// The Python that runs the API: $PETPOP_PYTHON, else the repo's .venv, else python3 on the PATH.
// Run as a script, it passes its arguments to that Python from the app's folder: node scripts/python.mjs server/body_editor.py users
import { existsSync } from 'node:fs';
import { spawn } from 'node:child_process';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

export const APP = resolve(dirname(fileURLToPath(import.meta.url)), '..');
export const REPO = resolve(APP, '../..');
export const SERVER = resolve(APP, 'server/body_editor.py');
/** Vite's command line: in the app's node_modules, or the workspace's where npm hoists it. */
export const VITE = [APP, REPO].map((d) => resolve(d, 'node_modules/vite/bin/vite.js')).find((p) => existsSync(p)) ?? 'vite';

export function python() {
  if (process.env.PETPOP_PYTHON) return process.env.PETPOP_PYTHON;
  const venv = resolve(REPO, '.venv/bin/python');
  return existsSync(venv) ? venv : 'python3';
}

/** Start a child that shares this terminal; when one of them ends, the others are stopped too. */
export function run(cmd, args, opts = {}) {
  const child = spawn(cmd, args, { stdio: 'inherit', cwd: APP, ...opts });
  child.on('error', (err) => {
    console.error(`could not start ${cmd}: ${err.message}`);
    process.exit(1);
  });
  return child;
}

export function together(children) {
  let stopping = false;
  const stop = (code) => {
    if (stopping) return;
    stopping = true;
    for (const c of children) if (c.exitCode === null) c.kill('SIGTERM');
    setTimeout(() => process.exit(code), 300);
  };
  for (const c of children) c.on('exit', (code) => stop(code ?? 0));
  for (const sig of ['SIGINT', 'SIGTERM']) process.on(sig, () => stop(0));
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const child = run(python(), process.argv.slice(2));
  child.on('exit', (code) => process.exit(code ?? 0));
}
