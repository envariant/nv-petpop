import { describe, expect, it } from 'vitest';
import { smoothPath } from './smooth';

const segs = (d: string) => [...d.matchAll(/C([-\d.]+),([-\d.]+) ([-\d.]+),([-\d.]+) ([-\d.]+),([-\d.]+)/g)].map((m) => m.slice(1).map(Number));

describe('smoothPath', () => {
  it('passes through every point, once round, closed', () => {
    const pts: [number, number][] = [[0, 0], [10, 0], [12, 5], [6, 9], [-1, 4]];
    const d = smoothPath(pts);
    expect(d.startsWith('M0.00,0.00')).toBe(true);
    expect(d.endsWith('Z')).toBe(true);
    expect(segs(d).map((s) => [s[4], s[5]])).toEqual([[10, 0], [12, 5], [6, 9], [-1, 4], [0, 0]]);
  });
  it('keeps points in a line a straight line', () => {
    const d = smoothPath([[0, 0], [5, 0], [10, 0], [15, 0], [15, 10], [0, 10]]);
    const [, second] = segs(d);                                 // (5,0) to (10,0), with a point in line either side
    expect(Math.abs(second[1]) + Math.abs(second[3])).toBeLessThan(1e-9);
  });
  it('keeps a sharp point (an ear\'s tip) a corner', () => {
    const s = segs(smoothPath([[0, 0], [10, 0], [5, 20]]));     // every corner turns past 55 degrees
    for (const [, , x2, y2, x, y] of s) expect([x2, y2]).toEqual([x, y]);
    expect(s[0].slice(0, 2)).toEqual([0, 0]);
  });
  it('does not overshoot beside bunched points', () => {
    // a long side, then a tight corner sampled densely: the curve stays inside the points' box
    const pts: [number, number][] = [[0, 0], [100, 0], [100.5, 0.1], [101, 0.5], [101, 1], [101, 50], [0, 50]];
    for (const s of segs(smoothPath(pts))) for (const x of [s[0], s[2]]) expect(x).toBeLessThan(101.6);
  });
  it('maps the points and drops repeats', () => {
    expect(smoothPath([[0, 0], [0, 0], [1, 0], [1, 1], [0, 0]], ([x, y]) => [x * 2, -y * 2]))
      .toMatch(/^M0\.00,0\.00C.* 2\.00,0\.00C.* 2\.00,-2\.00C.* 0\.00,0\.00Z$/);
  });
});
