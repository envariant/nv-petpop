/** The same rounding the server uses to tell shapes apart: every number to 4 places, keys sorted. */
export function canon(o: unknown): unknown {
  if (typeof o === 'number') return +o.toFixed(4);
  if (Array.isArray(o)) return o.map(canon);
  if (o && typeof o === 'object')
    return Object.fromEntries(Object.keys(o).sort().map((k) => [k, canon((o as Record<string, unknown>)[k])]));
  return o;
}

/** Two shapes are the same version when their keys match. */
export const shapeKey = (shape: unknown): string => JSON.stringify(canon(shape));

/** A value as its step shows it: 0.05 → two decimals, 1 → none. */
export function fmt(v: number, step: number): string {
  return v.toFixed(Math.max(0, -Math.floor(Math.log10(step))));
}
