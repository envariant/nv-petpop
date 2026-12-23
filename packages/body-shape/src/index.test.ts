// The body shape geometry on every breed's starting shape (make test-web runs it).
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { build, defaults, dragHandle, fitLeg, handles, HANDLES, PARAMS, validate, type Context, type Fit } from './index.js';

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
        const target: [number, number] = [h.point[0] + 0.03, h.point[1] - 0.02];
        dragHandle(s, c, h.id, target);
        expect(validate(s), `${id} ${h.id}`).toEqual([]);
        const after = handles(build(s, c)).find((x) => x.id === h.id)!.point;
        const miss = Math.hypot(after[0] - target[0], after[1] - target[1]);
        const was = Math.hypot(h.point[0] - target[0], h.point[1] - target[1]);
        // two parameters reach the point; one gets as near as its line through the point allows
        // (unless the leg can no longer reach: then it hangs straight and the joint follows the straight leg)
        const hangs = build(s, c).problems.length > 0 || (h.id === 'tail' && s.tail.kind === 'curled');  // a curl has no angle
        if (h.params.length === 2 && !hangs) expect(miss, `${id} ${h.id}`).toBeLessThan(0.003);
        else expect(miss, `${id} ${h.id}`).toBeLessThan(was);
        const own = new Set(h.params.map(([g, k]) => `${g}.${k}`));
        const b = JSON.parse(before);
        for (const [g, k] of PARAMS) if (!own.has(`${g}.${k}`)) expect(s[g][k], `${id} ${h.id} ${g}.${k}`).toBe(b[g][k]);
      }
    }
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
