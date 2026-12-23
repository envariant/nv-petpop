/** A closed outline drawn as a smooth curve through its points rather than straight lines between them. */
import type { Point } from '@petpop/body-shape';

const f = (p: Point) => `${p[0].toFixed(2)},${p[1].toFixed(2)}`;

/** How sharply an outline may turn at a point and still be smoothed: past it (an ear's tip, the nose) it stays a
 * corner. */
const CORNER = (55 * Math.PI) / 180;

/** An SVG path for the closed outline through pts, each mapped by `to`: a centripetal Catmull-Rom spline, written as
 * cubic Béziers. It passes through every point; points in a line stay a straight line; a point where the outline
 * turns sharply stays a corner; and no handle reaches past 40% of its segment, so the curve does not swing wide
 * where the points bunch up (a sampled corner beside a long side). */
export function smoothPath(pts: Point[], to: (p: Point) => Point = (p) => p): string {
  const P: Point[] = [];
  for (const q of pts.map(to)) {
    const last = P[P.length - 1];
    if (!last || Math.hypot(q[0] - last[0], q[1] - last[1]) > 1e-6) P.push(q);
  }
  if (P.length > 1 && Math.hypot(P[0][0] - P[P.length - 1][0], P[0][1] - P[P.length - 1][1]) <= 1e-6) P.pop();
  const n = P.length;
  if (n < 3) return n ? `M${P.map(f).join('L')}Z` : '';
  // the knots' spacing: the square root of each chord (centripetal)
  const r = P.map((p, i) => Math.sqrt(Math.hypot(P[(i + 1) % n][0] - p[0], P[(i + 1) % n][1] - p[1])));
  const sharp = P.map((p, i) => {
    const a = P[(i - 1 + n) % n], b = P[(i + 1) % n];
    const u = [p[0] - a[0], p[1] - a[1]], v = [b[0] - p[0], b[1] - p[1]];
    const cos = (u[0] * v[0] + u[1] * v[1]) / Math.max(Math.hypot(u[0], u[1]) * Math.hypot(v[0], v[1]), 1e-12);
    return Math.acos(Math.max(-1, Math.min(1, cos))) > CORNER;
  });
  /** the handle from p towards c, no longer than `most` */
  const cap = (p: Point, c: Point, most: number): Point => {
    const l = Math.hypot(c[0] - p[0], c[1] - p[1]);
    return l <= most ? c : [p[0] + ((c[0] - p[0]) * most) / l, p[1] + ((c[1] - p[1]) * most) / l];
  };
  let d = `M${f(P[0])}`;
  for (let i = 0; i < n; i++) {
    const p0 = P[(i - 1 + n) % n], p1 = P[i], p2 = P[(i + 1) % n], p3 = P[(i + 2) % n];
    const d1 = r[(i - 1 + n) % n], d2 = r[i], d3 = r[(i + 1) % n];
    const c = (a: number, x0: number, x1: number, x2: number, b: number) =>
      (a * a * x2 - b * b * x0 + (2 * a * a + 3 * a * b + b * b) * x1) / (3 * a * (a + b));
    const most = 0.4 * d2 * d2;                              // d2 is the root of the chord
    const c1: Point = sharp[i] ? p1 : cap(p1, [c(d1, p0[0], p1[0], p2[0], d2), c(d1, p0[1], p1[1], p2[1], d2)], most);
    const c2: Point = sharp[(i + 1) % n] ? p2 : cap(p2, [c(d3, p3[0], p2[0], p1[0], d2), c(d3, p3[1], p2[1], p1[1], d2)], most);
    d += `C${f(c1)} ${f(c2)} ${f(p2)}`;
  }
  return d + 'Z';
}
