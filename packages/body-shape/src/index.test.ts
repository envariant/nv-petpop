// The body shape geometry on every breed's starting shape (make test-web runs it).
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { build, defaults, fitLeg, validate, type Context, type Fit } from './index.js';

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
});
