#!/usr/bin/env node
// node packages/body-shape/src/cli.js < {"breeds": [{"id", "shape"?, "fit"?, "ctx"?}]}
// -> {id: {shape, parts, joints, pivots, nape, withers, problems, invalid}} on stdout: each breed's shape (its starting
// shape from fit and ctx when none is given) and the side view it draws. The Python tools resolve poses with it.
import { build, defaults, validate } from './index.js';

let raw = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (c) => (raw += c));
process.stdin.on('end', () => {
  const out = {};
  for (const b of JSON.parse(raw).breeds) {
    const shape = b.shape || defaults(b.fit, b.ctx);
    const { frame: _frame, ...view } = build(shape, b.ctx);
    out[b.id] = { shape, ...view, invalid: validate(shape) };
  }
  process.stdout.write(JSON.stringify(out));
});
