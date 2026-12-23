// The body shape geometry on every breed's starting shape (make test-web runs it).
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { build, defaults, dragHandle, fitLeg, handleRange, handles, HANDLES, levels, PARAMS, setLevel, upgrade, validate, type Context, type Fit } from './index.js';

const data = (name: string) => JSON.parse(readFileSync(new URL(`../../../data/breeds/${name}`, import.meta.url), 'utf8'));
const fits = data('dog_body_proportions.json').breeds as Record<string, Fit>;
const heads = data('dog_head_profiles.json').breeds;
const scale = data('dog_head_scale.json').breeds;
const ctx = (id: string): Context => ({ head: heads[id], headLengthCm: scale[id].head_cm.length,
  headSeen: (fits[id].head_seen as number) ?? 1, heightCm: fits[id].height_cm });

describe('body-shape-4', () => {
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
  it('sets every value but the tail kind (its own slider) and the height (the scale\'s) from a handle', () => {
    const drawn = new Set(HANDLES.flatMap((h) => h.params.map(([g, k]) => `${g}.${k}`)));
    expect(PARAMS.filter(([g, k]) => !drawn.has(`${g}.${k}`)).map(([g, k]) => `${g}.${k}`)).toEqual(['size.height']);
  });
  it('starts each breed at its standard height, and gives an older shape its breed\'s', () => {
    const s = defaults(fits.labrador, ctx('labrador'));
    expect(s.size.height).toBeCloseTo(fits.labrador.height_cm as number, 0);
    const { size: _size, ...rest } = s;
    const old = { ...rest, schema: 'body-shape-1' as const };
    const up = upgrade(old, 57.2);
    expect(up.schema).toBe('body-shape-4');
    expect(up.size.height).toBe(57);
    expect(validate(up)).toEqual([]);
    expect(old).not.toHaveProperty('size');
    expect(upgrade(s, 99)).toBe(s);
    // a body-shape-2 shape keeps its height, and its head meets the neck where it did: drawn the same
    const { pivot_x: _x, pivot_y: _y, ...head } = s.head;
    const two = { ...s, schema: 'body-shape-2' as const, head };
    const up2 = upgrade(two, 99);
    expect(up2.size.height).toBe(s.size.height);
    expect(JSON.stringify(build(up2, ctx('labrador')).parts)).toBe(JSON.stringify(build(s, ctx('labrador')).parts));
    // a body-shape-3 shape keeps its own pivot, moved to where the neck now meets it
    const three = upgrade({ ...s, schema: 'body-shape-3' as const, head: { ...s.head, pivot_x: 0.3, pivot_y: -0.1 } }, 99);
    expect(three.schema).toBe('body-shape-4');
    expect(three.head.pivot_x).toBeCloseTo(0.41, 9);
    expect(three.head.pivot_y).toBeCloseTo(-0.37, 9);
  });
  it('moves the brisket and the loin to a height, the feet staying on the ground', () => {
    for (const id of ['labrador', 'dachshund', 'great_dane', 'pug', 'greyhound']) {
      const s = defaults(fits[id], ctx(id)), c = ctx(id), at = levels(build(s, c));
      for (const [which, d] of [['brisket', 0.08], ['brisket', -0.08], ['loin', 0.05], ['loin', -0.03]] as const) {
        const t = setLevel(s, c, which, at[which] + d), b = build(t, c);
        expect(validate(t), `${id} ${which} ${d}`).toEqual([]);
        // past its range (a dachshund has almost no tuck-up to lose), the value stops at the range's end
        const key = which === 'brisket' ? 'depth' : 'tuck', [, , , lo, hi] = PARAMS.find((p) => p[0] === 'trunk' && p[1] === key)!;
        if (t.trunk[key] > lo + 1e-3 && t.trunk[key] < hi - 1e-3) expect(levels(b)[which], `${id} ${which} ${d}`).toBeCloseTo(at[which] + d, 2);
        expect(b.problems, `${id} ${which} ${d}`).toEqual([]);
        for (const leg of ['fore', 'hind'] as const) expect(b.joints[leg][3][1], `${id} ${which} ${d} ${leg}`).toBeLessThan(0.2);
        expect(t.fore.stance).toBe(s.fore.stance);
      }
    }
  });
  it('shows where each handle can go, through where it is now', () => {
    const c = ctx('labrador');
    const s = defaults(fits.labrador, c);
    for (const h of handles(build(s, c))) {
      const r = handleRange(s, c, h.id, 9);
      const on = h.pivot ? h.point : h.anchor;            // the pivot's reach is where it can sit on the head
      const near = (path: number[][]) => Math.min(...path.map((q) => Math.hypot(q[0] - on[0], q[1] - on[1])));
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
    const s = dragHandle(defaults(fits.labrador, c), c, 'neck-length', [10, 10]);
    expect(validate(s)).toEqual([]);
    expect(s.neck.length).toBe(0.9);
    const p = dragHandle(defaults(fits.labrador, c), c, 'head-pivot', [-10, -10]);   // the head far back: the pivot to the nose
    expect(validate(p)).toEqual([]);
    expect(p.head.pivot_x).toBe(0.8);
  });
  it('pivots the head in from the middle of the neck\'s flat end, and the pivot handle slides the head, the neck unchanged', () => {
    for (const id of ['labrador', 'pug', 'great_dane', 'greyhound']) {
      const c = ctx(id), s = defaults(fits[id], c), b = build(s, c);
      const partOf = (x: ReturnType<typeof build>, part: string) => x.parts.find(([p]) => p === part)![1];
      // the apex sits a quarter of the neck's thickness in from the middle of its flat end, along the normal
      const na = (s.neck.angle * Math.PI) / 180, dir = [Math.cos(na), Math.sin(na)];
      const N = [b.withers[0] + dir[0] * s.neck.length, b.withers[1] + dir[1] * s.neck.length], T = b.anchors.throat;
      const mid = [(N[0] + T[0]) / 2, (N[1] + T[1]) / 2], ap = b.anchors.nape;
      expect(ap[0], id).toBeCloseTo(mid[0] - dir[0] * 0.25 * s.neck.thick, 9);
      expect(ap[1], id).toBeCloseTo(mid[1] - dir[1] * 0.25 * s.neck.thick, 9);
      // drag the pivot handle: the head follows the pointer, the neck stays, the apex stays
      const h = handles(b).find((x) => x.id === 'head-pivot')!;
      const before = partOf(b, 'head'), body = JSON.stringify(b.regions.trunk);
      dragHandle(s, c, 'head-pivot', [h.anchor[0] - 0.03, h.anchor[1] + 0.02]);
      const a = build(s, c);
      expect(JSON.stringify(a.regions.trunk), id).toBe(body);
      expect(a.anchors.nape, id).toEqual(b.anchors.nape);
      const shift = partOf(a, 'head').map((q, i) => [q[0] - before[i][0], q[1] - before[i][1]]);
      for (const d of shift) { expect(d[0], id).toBeCloseTo(-0.03, 3); expect(d[1], id).toBeCloseTo(0.02, 3); }
      // and the head turns about the apex: tilting leaves the head's point on it where it was
      const eyeBefore = a.anchors.eye!, r0 = Math.hypot(eyeBefore[0] - a.anchors.nape[0], eyeBefore[1] - a.anchors.nape[1]);
      s.head.tilt += 10;
      const t = build(s, c), e = t.anchors.eye!;
      expect(Math.hypot(e[0] - t.anchors.nape[0], e[1] - t.anchors.nape[1]), id).toBeCloseTo(r0, 9);
    }
  });
  it('is quick enough to follow the pointer', () => {
    const c = ctx('labrador');
    const s = defaults(fits.labrador, c);
    const t0 = performance.now();
    for (let i = 0; i < 20; i++) dragHandle(s, c, 'nose', [s.trunk.length + 0.4 + i * 0.002, 1.3]);
    expect((performance.now() - t0) / 20).toBeLessThan(25);
  });
});
