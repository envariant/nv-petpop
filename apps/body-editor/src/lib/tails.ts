/** Each tail kind on this dog, as a small picture: its outline fitted into a w by h box (y down). */
import * as BS from '@petpop/body-shape';
import type { Point, Shape, TailKind } from '@petpop/body-shape';
import { smoothPath } from './smooth';

/** the width of each kind's cell in the strip over the tail slider, in pixels: a finger's breadth */
export const CELL = 56;

export function fitPath(poly: Point[], w: number, h: number): string {
  const xs = poly.map((p) => p[0]), ys = poly.map((p) => p[1]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const k = Math.min((w - 8) / Math.max(x1 - x0, 1e-6), (h - 8) / Math.max(y1 - y0, 1e-6));
  const ox = (w - (x1 - x0) * k) / 2, oy = (h - (y1 - y0) * k) / 2;
  return smoothPath(poly, ([a, b]) => [ox + (a - x0) * k, h - oy - (b - y0) * k]);
}

export function tailPictures(shape: Shape, w: number, h: number): { kind: TailKind; d: string }[] {
  return BS.TAILS.map((kind) => {
    const poly = BS.build({ ...shape, tail: { ...shape.tail, kind } }, null).regions.tail[0];
    return { kind, d: fitPath(poly, w, h) };
  });
}
