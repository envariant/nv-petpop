// Artwork drawn from a head's vector map (decisions 189 to 196), in the kiosk: petpop_library.artwork line for line,
// so the screen's mask bytes are the print's. Only + - * / and Math.sqrt (exactly rounded in IEEE doubles), in the
// same order as the Python; splines solved by hand; a circle from a rotation by literal constants. The module's
// documentation is the Python's.

export const EXT = 0.74;
export const MARGIN = 16 / 2048;
export const SUB = 4;
const PER = 16;
const CIRCLE = 64;
const COS = 0.9951847266721969;
const SIN = 0.0980171403295606;
const KINDS = ['region', 'band', 'shape', 'disc', 'outline'];
const PAIRED = ['ears', 'eyes', 'brows'];
const LANDMARKS: Record<string, string> = { 'ears/tip': 'ears_tip' };

type Pt = [number, number];
type Ring = Pt[];
export type Sized = number | { min: number; max: number };
export type Anchor = (string | number | Sized)[];
export interface ArtFeature {
  kind: string; region?: string; grow?: Sized; through?: Anchor[]; width?: Sized | Sized[]; at?: Anchor; radius?: Sized;
  mirror?: boolean; within?: string; optional?: boolean; op?: 'cut'; rings?: number[][][]; when?: string;
}
export interface Artwork { name: string; colours: string; about?: string; default_colour: string; size?: { default?: number }; features: ArtFeature[] }
export interface VectorMap {
  regions: Record<string, Pt[]>; island_nodes: Pt[]; landmarks?: Record<string, Pt>;
  landmark_nodes?: Record<string, Record<string, number>>; breed?: string;
  /** The breed's own coat layers (decision 197): artworks of outlines, drawn like any other. */
  artworks?: Artwork[];
}
export class MissingRegion extends Error {}

/** A breed's own coat layers (decision 197), painted in this order over colour A. */
export const COAT = ['coat_b', 'coat_c', 'coat_d'];
/** own_<region>: a breed's own artwork for a region, a switch that paints nothing itself. */
export const OWN = 'own_';
export const isSwitch = (name: string | null | undefined): boolean => !!name && name.startsWith(OWN);
/** Markings in the order they are painted (artwork.paint_order): the coat's layers bottom up, then the rest as given. */
export function paintOrder(names: (string | null | undefined)[]): string[] {
  const kept = [...new Set(names.filter((n): n is string => !!n && !isSwitch(n)))];
  return [...COAT.filter((n) => kept.includes(n)), ...kept.filter((n) => !COAT.includes(n))];
}
/** The map's own artwork (a breed's coat layer) of this name, or null. */
export const ownArtwork = (vm: VectorMap, name: string): Artwork | null => vm.artworks?.find((a) => a.name === name) ?? null;

// ------------------------------------------------------------------------------------------------- splines
function cyclicSecond(y: number[]): number[] {
  const n = y.length;
  if (n < 3) return new Array(n).fill(0);
  const d = y.map((_, i) => 6.0 * (y[(i + 1) % n] - 2.0 * y[i] + y[(i - 1 + n) % n]));
  const gamma = -4.0;
  const diag = new Array(n).fill(4.0);
  diag[0] = 4.0 - gamma;
  diag[n - 1] = 4.0 - 1.0 / gamma;
  const thomas = (rhs: number[]) => {
    const c = new Array(n).fill(0);
    const x = new Array(n).fill(0);
    c[0] = 1.0 / diag[0];
    x[0] = rhs[0] / diag[0];
    for (let i = 1; i < n; i++) {
      const den = diag[i] - c[i - 1];
      c[i] = 1.0 / den;
      x[i] = (rhs[i] - x[i - 1]) / den;
    }
    for (let i = n - 2; i >= 0; i--) x[i] = x[i] - c[i] * x[i + 1];
    return x;
  };
  const u = new Array(n).fill(0);
  u[0] = gamma;
  u[n - 1] = 1.0;
  const xs = thomas(d);
  const zs = thomas(u);
  const fac = (xs[0] + xs[n - 1] / gamma) / (1.0 + zs[0] + zs[n - 1] / gamma);
  return xs.map((x, i) => x - fac * zs[i]);
}

export class Closed {
  readonly p: Pt[];
  readonly n: number;
  private mx: number[];
  private my: number[];
  constructor(nodes: Pt[]) {
    this.p = nodes.map(([x, y]) => [x, y] as Pt);
    this.n = this.p.length;
    this.mx = cyclicSecond(this.p.map((p) => p[0]));
    this.my = cyclicSecond(this.p.map((p) => p[1]));
  }
  /** [x, y, dx/dt, dy/dt] at node t. */
  at(t0: number): [number, number, number, number] {
    const n = this.n;
    const t = t0 - Math.floor(t0 / n) * n;
    let i = Math.floor(t);
    if (i >= n) i = n - 1;
    const u = t - i;
    const j = (i + 1) % n;
    const a = 1.0 - u;
    const out: number[] = [];
    for (const [k, m] of [[0, this.mx], [1, this.my]] as [number, number[]][]) {
      const y0 = this.p[i][k], y1 = this.p[j][k], m0 = m[i], m1 = m[j];
      out.push(a * y0 + u * y1 + ((a * a * a - a) * m0 + (u * u * u - u) * m1) / 6.0);
    }
    for (const [k, m] of [[0, this.mx], [1, this.my]] as [number, number[]][]) {
      const y0 = this.p[i][k], y1 = this.p[j][k], m0 = m[i], m1 = m[j];
      out.push(y1 - y0 + ((1.0 - 3.0 * a * a) * m0 + (3.0 * u * u - 1.0) * m1) / 6.0);
    }
    return [out[0], out[1], out[2], out[3]];
  }
  ring(per = PER): Ring {
    const out: Ring = [];
    for (let k = 0; k < this.n * per; k++) {
      const [x, y] = this.at(k / per);
      out.push([x, y]);
    }
    return out;
  }
}

export function signedArea(ring: Ring): number {
  let s = 0.0;
  const n = ring.length;
  for (let i = 0; i < n; i++) {
    const [x0, y0] = ring[i];
    const [x1, y1] = ring[(i + 1) % n];
    s += x0 * y1 - x1 * y0;
  }
  return 0.5 * s;
}

function unit(dx: number, dy: number): Pt {
  let d = Math.sqrt(dx * dx + dy * dy);
  if (d < 1e-12) d = 1e-12;
  return [dx / d, dy / d];
}

function outward(s: Closed, t: number): [number, number, number, number] {
  const [x, y, dx, dy] = s.at(t);
  const [tx, ty] = unit(dx, dy);
  if (signedArea(s.p) < 0) return [x, y, -ty, tx];
  return [x, y, ty, -tx];
}

function natural(knots: number[], y: number[]): number[] {
  const n = y.length;
  const m = new Array(n).fill(0);
  if (n < 3) return m;
  const a = new Array(n).fill(0), b = new Array(n).fill(0), c = new Array(n).fill(0), d = new Array(n).fill(0);
  for (let i = 1; i < n - 1; i++) {
    const h0 = knots[i] - knots[i - 1];
    const h1 = knots[i + 1] - knots[i];
    a[i] = h0;
    b[i] = 2.0 * (h0 + h1);
    c[i] = h1;
    d[i] = 6.0 * ((y[i + 1] - y[i]) / h1 - (y[i] - y[i - 1]) / h0);
  }
  const cp = new Array(n).fill(0), dp = new Array(n).fill(0);
  for (let i = 1; i < n - 1; i++) {
    const den = b[i] - a[i] * cp[i - 1];
    cp[i] = c[i] / den;
    dp[i] = (d[i] - a[i] * dp[i - 1]) / den;
  }
  for (let i = n - 2; i > 0; i--) m[i] = dp[i] - cp[i] * m[i + 1];
  return m;
}

function openCurve(points: Pt[], per = 24): Ring {
  const n = points.length;
  if (n === 2) {
    const [[x0, y0], [x1, y1]] = points;
    const out: Ring = [];
    for (let k = 0; k < per; k++) out.push([x0 + (x1 - x0) * (k / (per - 1)), y0 + (y1 - y0) * (k / (per - 1))]);
    return out;
  }
  const knots = [0.0];
  for (let i = 1; i < n; i++) {
    const dx = points[i][0] - points[i - 1][0], dy = points[i][1] - points[i - 1][1];
    knots.push(knots[knots.length - 1] + Math.sqrt(dx * dx + dy * dy));
  }
  const mx = natural(knots, points.map((p) => p[0]));
  const my = natural(knots, points.map((p) => p[1]));
  const total = per * (n - 1);
  const out: Ring = [];
  let i = 0;
  for (let k = 0; k <= total; k++) {
    const s = knots[n - 1] * (k / total);
    while (i < n - 2 && s > knots[i + 1]) i++;
    const h = knots[i + 1] - knots[i];
    const u = (s - knots[i]) / h;
    const a = 1.0 - u;
    const xy: number[] = [];
    for (const [p, m] of [[0, mx], [1, my]] as [number, number[]][]) {
      xy.push(a * points[i][p] + u * points[i + 1][p] + ((a * a * a - a) * m[i] + (u * u * u - u) * m[i + 1]) * (h * h) / 6.0);
    }
    out.push([xy[0], xy[1]]);
  }
  return out;
}

// ------------------------------------------------------------------------------------------------- anchors
export function sized(v: Sized, size: number): number {
  return typeof v === 'object' ? v.min + size * (v.max - v.min) : v;
}

function nodesOf(vm: VectorMap, region: string): Pt[] {
  if (region === 'island') return vm.island_nodes;
  const r = vm.regions[region];
  if (!r) throw new MissingRegion(`no ${region} in ${vm.breed ?? 'this'} map`);
  return r;
}

export function sizeOf(vm: VectorMap, region: string): number {
  return Math.sqrt(Math.abs(signedArea(nodesOf(vm, region))));
}

function landmarkNode(vm: VectorMap, region: string, name: string): number {
  const m = /^\s*([a-z_]+)\s*(?:([+-])\s*([0-9.]+))?\s*$/.exec(name);
  const marks = vm.landmark_nodes![region];
  if (!m || !(m[1] in marks)) throw new Error(`no landmark ${name} on ${region}`);
  let k = marks[m[1]];
  if (m[2]) k = k + parseFloat(m[3]) * (m[2] === '+' ? 1.0 : -1.0);
  return k;
}

export function anchor(vm: VectorMap, a: Anchor, size = 0.5): Pt {
  if (!Array.isArray(a) || a.length < 2) throw new Error(`an anchor is [region, node] or [region, node, out]`);
  const region = a[0] as string;
  let node = a[1] as string | number;
  const rest = a.slice(2);
  let side = 1.0;
  if (rest.length && (rest[0] === 'L' || rest[0] === 'R')) side = rest.shift() === 'R' ? -1.0 : 1.0;
  if (typeof node === 'string' && vm.landmark_nodes?.[region]) node = landmarkNode(vm, region, node);
  else if (typeof node === 'string' && !LANDMARKS[`${region}/${node}`] && !vm.regions[region]) throw new MissingRegion(`no ${region} in ${vm.breed ?? 'this'} map`);
  if (typeof node === 'string') {
    const key = LANDMARKS[`${region}/${node}`];
    if (!key) throw new Error(`no landmark ${node} on ${region}`);
    const p = vm.landmarks?.[key];
    if (!p) throw new MissingRegion(`no ${region} in ${vm.breed ?? 'this'} map`);
    return [p[0] * side, p[1]];
  }
  const [x, y, nx, ny] = outward(new Closed(nodesOf(vm, region)), node);
  const out = rest.length ? sized(rest[0] as Sized, size) : 0.0;
  const s = sizeOf(vm, region);
  return [(x + out * s * nx) * side, y + out * s * ny];
}

// ------------------------------------------------------------------------------------------------- features
function grown(s: Closed, g: number, per = PER): Ring {
  const out: Ring = [];
  for (let k = 0; k < s.n * per; k++) {
    const [x, y, nx, ny] = outward(s, k / per);
    out.push([x + g * nx, y + g * ny]);
  }
  return out;
}

function band(points: Pt[], width: number | number[]): Ring {
  const c = openCurve(points);
  const w = Array.isArray(width) ? width : new Array(points.length).fill(width);
  if (w.length !== points.length) throw new Error(`a band's width is one number or one per anchor`);
  const d = [0.0];
  for (let i = 1; i < points.length; i++) {
    const dx = points[i][0] - points[i - 1][0], dy = points[i][1] - points[i - 1][1];
    d.push(d[d.length - 1] + Math.sqrt(dx * dx + dy * dy));
  }
  const s = [0.0];
  for (let i = 1; i < c.length; i++) {
    const dx = c[i][0] - c[i - 1][0], dy = c[i][1] - c[i - 1][1];
    s.push(s[s.length - 1] + Math.sqrt(dx * dx + dy * dy));
  }
  const left: Ring = [], right: Ring = [];
  let j = 0;
  for (let i = 0; i < c.length; i++) {
    const at = s[i] / s[s.length - 1] * d[d.length - 1];
    while (j < d.length - 2 && at > d[j + 1]) j++;
    let f = (at - d[j]) / (d[j + 1] - d[j]);
    if (f < 0.0) f = 0.0;
    if (f > 1.0) f = 1.0;
    const half = (w[j] + f * (w[j + 1] - w[j])) / 2.0;
    const a = i > 0 ? i - 1 : 0, b = i < c.length - 1 ? i + 1 : i;
    const [tx, ty] = unit(c[b][0] - c[a][0], c[b][1] - c[a][1]);
    left.push([c[i][0] - ty * half, c[i][1] + tx * half]);
    right.push([c[i][0] + ty * half, c[i][1] - tx * half]);
  }
  return [...left, ...right.reverse()];
}

function circle(cx: number, cy: number, r: number): Ring {
  const out: Ring = [];
  let x = 1.0, y = 0.0;
  for (let k = 0; k < CIRCLE; k++) {
    out.push([cx + r * x, cy + r * y]);
    [x, y] = [x * COS - y * SIN, x * SIN + y * COS];
  }
  return out;
}

const mirrored = (rings: Ring[]): Ring[] => rings.map((ring) => [...ring].reverse().map(([x, y]) => [-x, y] as Pt));

function regionRings(vm: VectorMap, region: string, g = 0.0): Ring[] {
  const ring = grown(new Closed(nodesOf(vm, region)), g);
  return PAIRED.includes(region) ? [ring, ...mirrored([ring])] : [ring];
}

export function outlineRings(rings: number[][][], g: number): Ring[] {
  return rings.map((r, i) => {
    let pts: Pt[] = r.map(([x, y]) => [x, y] as Pt);
    if (pts.length < 3) throw new Error(`an outline's ring needs 3 points or more, not ${pts.length}`);
    if ((signedArea(pts) > 0.0) !== (i === 0)) pts = pts.reverse();
    return g !== 0.0 ? grown(new Closed(pts), i === 0 ? g : -g) : new Closed(pts).ring();
  });
}

function featureRings(vm: VectorMap, f: ArtFeature, size: number): Ring[] {
  if (!KINDS.includes(f.kind)) throw new Error(`a feature's kind is one of ${KINDS.join(', ')}, not ${f.kind}`);
  let rings: Ring[];
  if (f.kind === 'outline') {
    rings = outlineRings(f.rings!, sized(f.grow ?? 0.0, size));
  } else if (f.kind === 'region') {
    if (!vm.regions[f.region!]) throw new MissingRegion(`no ${f.region} in ${vm.breed ?? 'this'} map`);
    rings = regionRings(vm, f.region!, sized(f.grow ?? 0.0, size));
  } else if (f.kind === 'disc') {
    const [cx, cy] = anchor(vm, f.at!, size);
    rings = [circle(cx, cy, sized(f.radius!, size) * sizeOf(vm, f.at![0] as string))];
  } else {
    const pts = f.through!.map((a) => anchor(vm, a, size));
    if (f.kind === 'band') {
      const w = f.width ?? 0.03;
      rings = [band(pts, Array.isArray(w) ? w.map((x) => sized(x, size)) : sized(w, size))];
    } else rings = [pts.length >= 3 ? new Closed(pts).ring() : pts];
  }
  return f.mirror ? [...rings, ...mirrored(rings)] : rings;
}

// ------------------------------------------------------------------------------------------------- the mask
/** (px * sub)^2 bytes, 1 where a sub-sample is inside the rings (nonzero winding), row 0 at v = 1. */
export function fill(rings: Ring[], px: number, sub = SUB): Uint8Array {
  const n = px * sub;
  const scale = (1.0 - 2.0 * MARGIN) / (2.0 * EXT) * n;
  const out = new Uint8Array(n * n);
  const rows = new Map<number, [number, number][]>();
  for (const ring of rings) {
    const m = ring.length;
    for (let i = 0; i < m; i++) {
      const [ax, ay] = ring[i];
      const [bx, by] = ring[(i + 1) % m];
      const x0 = 0.5 * n + ax * scale, y0 = 0.5 * n - ay * scale, x1 = 0.5 * n + bx * scale, y1 = 0.5 * n - by * scale;
      if (y1 === y0) continue;
      const up = y1 > y0;
      const lo = up ? y0 : y1, hi = up ? y1 : y0;
      const first = Math.max(Math.ceil(lo - 0.5), 0);
      const last = Math.min(Math.ceil(hi - 0.5) - 1, n - 1);
      const dx = x1 - x0, dy = y1 - y0;
      for (let r = first; r <= last; r++) {
        const yc = r + 0.5;
        const x = x0 + (yc - y0) * dx / dy;
        let cs = rows.get(r);
        if (!cs) rows.set(r, (cs = []));
        cs.push([x, up ? 1 : -1]);
      }
    }
  }
  for (const [r, cs] of rows) {
    cs.sort((p, q) => p[0] - q[0] || p[1] - q[1]);
    let wind = 0;
    for (let k = 0; k < cs.length - 1; k++) {
      wind += cs[k][1];
      if (wind !== 0) {
        const a = Math.max(Math.ceil(cs[k][0] - 0.5), 0);
        const b = Math.min(Math.ceil(cs[k + 1][0] - 0.5), n);
        if (b > a) out.fill(1, r * n + a, r * n + b);
      }
    }
  }
  return out;
}

/** px^2 bytes: each texel's share of its sub-samples inside, (count * 255 + sub^2 / 2) // sub^2. */
export function coverage(bits: Uint8Array, px: number, sub = SUB): Uint8Array {
  const n = px * sub;
  const out = new Uint8Array(px * px);
  const half = Math.floor((sub * sub) / 2);
  for (let r = 0; r < px; r++) {
    for (let c = 0; c < px; c++) {
      let count = 0;
      for (let j = 0; j < sub; j++) {
        const row = (r * sub + j) * n + c * sub;
        for (let i = 0; i < sub; i++) count += bits[row + i];
      }
      out[r * px + c] = Math.floor((count * 255 + half) / (sub * sub));
    }
  }
  return out;
}

export const defaultSize = (art: Artwork) => art.size?.default ?? 0.5;

const clamp = (size: number | undefined, dflt: number) => (size === undefined ? dflt : Math.min(Math.max(size, 0.0), 1.0));

/** `on`: the markings on (a feature "when" one of them is drawn; undefined: every feature); `sizes`: their sizes. */
export function bits(vm: VectorMap, art: Artwork, px: number, size?: number, on?: string[], sizes?: Record<string, number>): Uint8Array {
  const own = clamp(size, defaultSize(art));
  const n = px * SUB;
  const out = new Uint8Array(n * n);
  for (const f of art.features) {
    if (f.when !== undefined && on !== undefined && !on.includes(f.when)) continue;
    const fsize = f.when !== undefined ? clamp(sizes?.[f.when], 0.5) : own;
    let m: Uint8Array;
    try {
      m = fill(featureRings(vm, f, fsize), px);
    } catch (e) {
      if (e instanceof MissingRegion && f.optional) continue;
      throw e;
    }
    if (f.within) {
      const w = fill(regionRings(vm, f.within), px);
      for (let i = 0; i < m.length; i++) m[i] &= w[i];
    }
    if (f.op === 'cut') for (let i = 0; i < out.length; i++) out[i] &= 1 - m[i];
    else for (let i = 0; i < out.length; i++) out[i] |= m[i];
  }
  const island = fill([new Closed(nodesOf(vm, 'island')).ring()], px);
  for (let i = 0; i < out.length; i++) out[i] &= island[i];
  return out;
}

/** px^2 bytes: the artwork on this head at this size (row 0 at v = 1), with these markings on, as the print draws it. */
export function artworkMask(vm: VectorMap, art: Artwork, px = 1024, size?: number, on?: string[], sizes?: Record<string, number>): Uint8Array {
  return coverage(bits(vm, art, px, size, on, sizes), px);
}
