// Development: the API on :8766 and the app on :5176 with hot reload. Open http://127.0.0.1:5176/  (Ctrl-C stops both.)
// BODY_EDITOR_PORT moves the API; the app's proxy follows it.
import { python, run, together, SERVER, VITE } from './python.mjs';

const port = process.env.BODY_EDITOR_PORT ?? '8766';
const api = run(python(), [SERVER, 'serve', '--port', port]);
const vite = run(process.execPath, [VITE], {
  env: { ...process.env, BODY_EDITOR_API: `http://127.0.0.1:${port}` },
});
together([api, vite]);
