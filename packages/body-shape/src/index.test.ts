// The body shape geometry on every breed's starting shape (make test-web runs it).
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { build, defaults, dragHandle, fitLeg, handleRange, handles, HANDLES, PARAMS, validate, type Context, type Fit } from './index.js';

const data = (name: string) => JSON.parse(readFileSync(new URL(`../../../data/breeds/${name}`, import.meta.url), 'utf8'));
const fits = data('dog_body_proportions.json').breeds as Record<string, Fit>;
const heads = data('dog_head_profiles.json').breeds;
const scale = data('dog_head_scale.json').breeds;
const ctx = (id: string): Context => ({ head: heads[id], headLengthCm: scale[id].head_cm.length,
  headSeen: (fits[id].head_seen as number) ?? 1, heightCm: fits[id].height_cm });

describe('body-shape-1', () => {
  it('starts every breed valid, standing, with every part', () => {
    for (const id of Object.keys(fits)) {
      const s = defaults(fits[id], ctx(id));
      expect(validate(s), id).toEqual([]);
      const b = build(s, ctx(id));
      expect(b.problems, id).toEqual([]);
      for (const leg of ['fore', 'hind'] as const) expect(b.joints[leg][3][1], id).toBeLessThan(0.2);
      expect(new Set(b.parts.map(([p]) => p)), id).toEqual(new Set(['far', 'body', 'head', 'ear', 'dark']));
    }
  });
  it('says when a leg is too short, and fitting it brings the foot down', () => {
    const s = defaults(fits.labrador, ctx('labrador'));
    s.fore.upper = 0.1;
    s.fore.lower = 0.1;
    expect(build(s).problems.map((p) => p.leg)).toEqual(['fore']);
    fitLeg(s, 'fore', 0.97);
    expect(build(s).problems).toEqual([]);
  });
  it('moves the pivots with the lean', () => {
    const s = defaults(fits.labrador, ctx('labrador'));
    const before = build(s).pivots;
    s.trunk.lean += 10;
    const after = build(s).pivots;
    expect(after.hind[1]).toBeLessThan(before.hind[1]);
    expect(after.fore[1]).toBeGreaterThan(before.fore[1]);
  });
  it('lands every handle where it is dragged, changing only its own parameters', () => {
    for (const id of ['labrador', 'pug', 'dachshund', 'great_dane']) {
      const c = ctx(id);
      const hs = handles(build(defaults(fits[id], c), c));
      expect(hs.map((h) => h.id)).toEqual(HANDLES.map((h) => h.id));
      for (const h of hs) {
        const s = defaults(fits[id], c);
        const before = JSON.stringify(s);
        // a grip is pulled 0.02 out along its axis; any other handle to a point nearby
        const from = h.anchor;
        const target: [number, number] = h.axis ? [from[0] + 0.02 * h.axis[0], from[1] + 0.02 * h.axis[1]]
          : [from[0] + 0.03, from[1] - 0.02];
        dragHandle(s, c, h.id, target);
        expect(validate(s), `${id} ${h.id}`).toEqual([]);
        const after = handles(build(s, c)).find((x) => x.id === h.id)!.anchor;
        const miss = Math.hypot(after[0] - target[0], after[1] - target[1]);
        const was = Math.hypot(from[0] - target[0], from[1] - target[1]);
        // two parameters reach the point; one gets as near as its line through the point allows
        // (unless the leg can no longer reach: then it hangs straight and the joint follows the straight leg)
        const hangs = build(s, c).problems.length > 0 || (h.id === 'tail' && s.tail.kind === 'curled');  // a curl has no angle
        if (h.params.length === 2 && !hangs) expect(miss, `${id} ${h.id}`).toBeLessThan(0.003);
        // a grip goes the distance along its axis (a width can shift the section a little, as a foot's grows)
        if (h.axis) {
          const moved = (after[0] - from[0]) * h.axis[0] + (after[1] - from[1]) * h.axis[1];
          expect(Math.abs(moved - 0.02), `${id} ${h.id}`).toBeLessThan(0.003);
        }
        else expect(miss, `${id} ${h.id}`).toBeLessThan(was);
        const own = new Set(h.params.map(([g, k]) => `${g}.${k}`));
        const b = JSON.parse(before);
        for (const [g, k] of PARAMS) if (!own.has(`${g}.${k}`)) expect(s[g][k], `${id} ${h.id} ${g}.${k}`).toBe(b[g][k]);
      }
    }
  });
  it('sets every value but the tail kind from a handle', () => {
    const drawn = new Set(HANDLES.flatMap((h) => h.params.map(([g, k]) => `${g}.${k}`)));
    expect(PARAMS.filter(([g, k]) => !drawn.has(`${g}.${k}`))).toEqual([]);
  });
  it('shows where each handle can go, through where it is now', () => {
    const c = ctx('labrador');
    const s = defaults(fits.labrador, c);
    for (const h of handles(build(s, c))) {
      const r = handleRange(s, c, h.id, 9);
      const near = (path: number[][]) => Math.min(...path.map((q) => Math.hypot(q[0] - h.anchor[0], q[1] - h.anchor[1])));
      if (h.params.length === 1) expect(r.ends, h.id).not.toBeNull();
      else expect(r.outline!.length, h.id).toBe(36);
      // the handle lies on its own path (a 2-parameter handle on both): within a sampling step of it
      for (const path of r.paths) expect(near(path), h.id).toBeLessThan(0.15);
    }
    expect(JSON.stringify(s)).toBe(JSON.stringify(defaults(fits.labrador, c)));   // the shape is left alone
  });
  it('draws each width grip on its section\'s centre line, across it', () => {
    const c = ctx('labrador');
    const b = build(defaults(fits.labrador, c), c);
    const hs = handles(b);
    const j = b.joints.hind;
    const thigh = hs.find((h) => h.id === 'hind-upper_w')!;
    const d = [j[1][0] - j[0][0], j[1][1] - j[0][1]];
    // on the line from the hip to the stifle
    const cross = (thigh.point[0] - j[0][0]) * d[1] - (thigh.point[1] - j[0][1]) * d[0];
    expect(Math.abs(cross) / Math.hypot(d[0], d[1])).toBeLessThan(1e-9);
    // and its arrow across it
    expect(Math.abs(thigh.axis![0] * d[0] + thigh.axis![1] * d[1])).toBeLessThan(1e-9);
  });
  it('keeps a handle inside its ranges when dragged far away', () => {
    const c = ctx('labrador');
    const s = dragHandle(defaults(fits.labrador, c), c, 'nape', [10, 10]);
    expect(validate(s)).toEqual([]);
    expect(s.neck.length).toBe(0.9);
  });
  it('is quick enough to follow the pointer', () => {
    const c = ctx('labrador');
    const s = defaults(fits.labrador, c);
    const t0 = performance.now();
    for (let i = 0; i < 20; i++) dragHandle(s, c, 'nose', [s.trunk.length + 0.4 + i * 0.002, 1.3]);
    expect((performance.now() - t0) / 20).toBeLessThan(25);
  });
});
