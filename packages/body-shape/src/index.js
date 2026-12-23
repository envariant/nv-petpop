// A dog's side view from a few parameters (schema body-shape-4): the one geometry the body editor draws
// (apps/body-editor) and the scripts read (node packages/body-shape/src/cli.js < input.json). Plain JavaScript, no
// dependencies, browser or node; its types are in index.d.ts.
//
// Units: the height at the withers is 1 (H); x points to the nose, y up, the ground at y = 0, the rump at x = 0.
// size.height is that height in cm: it scales the whole dog, head and all, and nothing else depends on it. Only
// shapes of this schema are read: when it changes, the stored versions are converted once, not on every read.
//
// The trunk is one primitive, trunk and neck together: a rounded polygon from the rump over the withers up the neck
// to the nape, down the throat and the chest to the brisket, back along the underline and up the rear.
//   inflate   0 is a wedge (a small rump, the underline rising to it), 1 an oblong (the rear as deep as the chest)
//   lean      the trunk tilted about the withers, in degrees: above 0 the rump drops below the withers
//   neck      its angle above the horizontal and its length from the withers to the nape, and its thickness there;
//             the neck does not tilt with the trunk, so the lean sets how high the back sits under the nape
// Each leg hangs from a pivot fixed in the trunk, (u, v): u from the rump (0) to the brisket (1), v from the
// underline (0) to the topline (1), so it moves as the trunk is reshaped or leans. A leg is three sections (fore:
// upper arm, forearm, pastern; hind: thigh, second thigh, hock) and a foot, each with a length and a width. The foot
// stands on the ground at `stance` from the pivot; the pastern (or hock) rises from it at its angle from the
// vertical, and the two upper sections bend to meet it, the elbow back, the stifle forward. A leg too short to
// reach the ground hangs straight, and says by how much.
// The head is the breed's own mesh outline at its researched length (times size), tilted about its pivot, which sits
// on the neck's apex: in from the middle of the neck's flat end (the side from the nape to the throat) along its
// normal, by a quarter of the neck's thickness (NECK_IN), inside the neck, so it follows from the neck's shape alone. Which point of the head that is, is (pivot_x, pivot_y): pivot_x from the
// back of the skull (0) to the nose (1), pivot_y below (-) or above the eye's centre in head depths; moving it
// slides the head over the apex, the neck unchanged.
const SCHEMA = 'body-shape-4';
/** how far the head's pivot sits in from the middle of the neck's flat end, along its normal, in neck thicknesses */
const NECK_IN = 0.25;
/** the head's pivot to start from: the point of the head that sat on the neck's pivot point in the breeds' starting
 * shapes before the pivot could move (the median over every breed) */
const PIVOT = { pivot_x: 0.33, pivot_y: -0.39 };
const TAILS = ['bob', 'curled', 'sickle', 'plume', 'sabre', 'whip', 'otter'];

// Every parameter: group, key, label, min, max, step, unit (H: a fraction of the height, shown in cm too).
const PARAMS = [
  ['size', 'height', 'Height at the withers', 10, 110, 0.5, 'cm'],
  ['trunk', 'length', 'Length, rump to chest', 0.7, 2.4, 0.01, 'H'],
  ['trunk', 'depth', 'Depth, withers to brisket', 0.2, 0.8, 0.01, 'H'],
  ['trunk', 'inflate', 'Wedge to oblong', 0, 1, 0.01, ''],
  ['trunk', 'tuck', 'Tuck-up at the loin', 0, 0.4, 0.01, 'H'],
  ['trunk', 'lean', 'Lean: rump below the withers', -15, 25, 0.5, 'deg'],
  ['trunk', 'round', 'Roundness', 0, 1, 0.01, ''],
  ['trunk', 'chest', 'Forechest', -0.05, 0.25, 0.01, 'H'],
  ['neck', 'angle', 'Neck angle', 0, 90, 1, 'deg'],
  ['neck', 'length', 'Neck length', 0.1, 0.9, 0.01, 'H'],
  ['neck', 'thick', 'Neck thickness', 0.08, 0.7, 0.01, 'H'],
  ['head', 'size', 'Head size', 0.5, 2, 0.01, 'x'],
  ['head', 'tilt', 'Head tilt, nose up', -45, 45, 1, 'deg'],
  ['head', 'pivot_x', 'Pivot, back of the skull to the nose', 0, 0.8, 0.01, ''],
  ['head', 'pivot_y', 'Pivot, below or above the eye', -1, 0.6, 0.01, ''],
  ['fore', 'u', 'Pivot, rump to chest', 0.5, 1.05, 0.01, ''],
  ['fore', 'v', 'Pivot, belly to back', 0, 1, 0.01, ''],
  ['fore', 'upper', 'Upper arm length', 0.02, 0.8, 0.005, 'H'],
  ['fore', 'upper_w', 'Upper arm width', 0.03, 0.5, 0.005, 'H'],
  ['fore', 'lower', 'Forearm length', 0.02, 0.9, 0.005, 'H'],
  ['fore', 'lower_w', 'Forearm width', 0.02, 0.4, 0.005, 'H'],
  ['fore', 'pastern', 'Pastern length', 0.02, 0.4, 0.005, 'H'],
  ['fore', 'pastern_w', 'Pastern width', 0.02, 0.3, 0.005, 'H'],
  ['fore', 'pastern_angle', 'Pastern slope', -10, 45, 1, 'deg'],
  ['fore', 'foot', 'Foot length', 0.04, 0.35, 0.005, 'H'],
  ['fore', 'stance', 'Foot, ahead of the pivot', -0.4, 0.4, 0.005, 'H'],
  ['hind', 'u', 'Pivot, rump to chest', -0.05, 0.5, 0.01, ''],
  ['hind', 'v', 'Pivot, belly to back', 0, 1, 0.01, ''],
  ['hind', 'upper', 'Thigh length', 0.02, 0.8, 0.005, 'H'],
  ['hind', 'upper_w', 'Thigh width', 0.03, 0.8, 0.005, 'H'],
  ['hind', 'lower', 'Second thigh length', 0.02, 0.8, 0.005, 'H'],
  ['hind', 'lower_w', 'Second thigh width', 0.02, 0.4, 0.005, 'H'],
  ['hind', 'pastern', 'Hock length', 0.02, 0.45, 0.005, 'H'],
  ['hind', 'pastern_w', 'Hock width', 0.02, 0.3, 0.005, 'H'],
  ['hind', 'pastern_angle', 'Hock slope', -20, 40, 1, 'deg'],
  ['hind', 'foot', 'Foot length', 0.04, 0.35, 0.005, 'H'],
  ['hind', 'stance', 'Foot, ahead of the pivot', -0.6, 0.3, 0.005, 'H'],
  ['tail', 'angle', 'Tail angle, up from level', -110, 110, 1, 'deg'],
  ['tail', 'length', 'Tail length', 0.03, 0.9, 0.005, 'H'],
  ['tail', 'width', 'Tail width', 0.02, 0.3, 0.005, 'H'],
];
const GROUPS = { size: 'Size', trunk: 'Trunk', neck: 'Neck', head: 'Head', fore: 'Fore leg', hind: 'Hind leg', tail: 'Tail' };

// ------------------------------------------------------------------ vectors and curves
const add = (a, b) => [a[0] + b[0], a[1] + b[1]];
const sub = (a, b) => [a[0] - b[0], a[1] - b[1]];
const mul = (a, k) => [a[0] * k, a[1] * k];
const len = (a) => Math.hypot(a[0], a[1]);
const unit = (a) => { const l = len(a) || 1; return [a[0] / l, a[1] / l]; };
const lerp = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
const rot = (p, c, ang) => {
  const s = Math.sin(ang), co = Math.cos(ang), dx = p[0] - c[0], dy = p[1] - c[1];
  return [c[0] + dx * co - dy * s, c[1] + dx * s + dy * co];
};
const rad = (d) => (d * Math.PI) / 180;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

/** A quadratic Bezier from p0 to p2 that passes through p1 at its middle, as n points. */
function bezier(p0, p1, p2, n) {
  const c = [2 * p1[0] - (p0[0] + p2[0]) / 2, 2 * p1[1] - (p0[1] + p2[1]) / 2];
  const out = [];
  for (let i = 0; i < n; i++) {
    const t = i / (n - 1), a = (1 - t) * (1 - t), b = 2 * (1 - t) * t, d = t * t;
    out.push([a * p0[0] + b * c[0] + d * p2[0], a * p0[1] + b * c[1] + d * p2[1]]);
  }
  return out;
}

/** A polygon with bowed sides and rounded corners: side i runs from corner i to corner i + 1 through through[i];
 * corner i is rounded off as an arc of about radius[i], tangent to both sides. */
function roundedPolygon(corners, through, radius, n = 10) {
  const m = corners.length;
  const sides = corners.map((c, i) => bezier(c, through[i], corners[(i + 1) % m], 48));
  const arcs = sides.map((sd) => { const a = [0]; for (let k = 1; k < sd.length; k++) a.push(a[k - 1] + len(sub(sd[k], sd[k - 1]))); return a; });
  const total = arcs.map((a) => a[a.length - 1]);
  const cut = corners.map((_, j) => {
    const sin = sides[(j - 1 + m) % m], sout = sides[j];
    const u = unit(sub(sin[sin.length - 4], sin[sin.length - 1])), v = unit(sub(sout[3], sout[0]));
    const theta = Math.acos(clamp(u[0] * v[0] + u[1] * v[1], -1, 1));
    return Math.min(radius[j] / Math.tan(Math.max(theta, 1e-3) / 2), 0.45 * total[(j - 1 + m) % m], 0.45 * total[j]);
  });
  const at = (i, s) => {
    const a = arcs[i];
    let k = 1;
    while (k < a.length - 1 && a[k] < s) k++;
    const d = sub(sides[i][k], sides[i][k - 1]);
    const t = (s - a[k - 1]) / Math.max(a[k] - a[k - 1], 1e-9);
    return [add(sides[i][k - 1], mul(d, t)), unit(d)];
  };
  const pts = [];
  for (let i = 0; i < m; i++) {
    const j = (i + 1) % m;
    sides[i].forEach((p, k) => { if (arcs[i][k] > cut[i] && arcs[i][k] < total[i] - cut[j]) pts.push(p); });
    const [p0, d0] = at(i, total[i] - cut[j]);
    const [p3, d3] = at(j, cut[j]);
    const turn = Math.acos(clamp(d0[0] * d3[0] + d0[1] * d3[1], -1, 1));
    const h = (4 / 3) * Math.tan(turn / 4) * len(sub(p3, p0)) / (2 * Math.max(Math.sin(turn / 2), 1e-6));
    const p1 = add(p0, mul(d0, h)), p2 = sub(p3, mul(d3, h));
    for (let k = 0; k < n; k++) {
      const t = k / (n - 1), a = (1 - t) ** 3, b = 3 * (1 - t) ** 2 * t, c = 3 * (1 - t) * t * t, d = t ** 3;
      pts.push([a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]]);
    }
  }
  return pts;
}

/** How far each leg section's sides bow out at its middle, as a share of its mean width: most on the thigh and the
 * upper arm, which carry the muscle, least on the pastern and hock. The drawing's alone; no parameter sets it. */
const BULGE = { fore: [0.16, 0.08, 0.03], hind: [0.22, 0.12, 0.03] };
const bulged = (w0, w1, bulge, t) => w0 + (w1 - w0) * t + bulge * ((w0 + w1) / 2) * Math.sin(Math.PI * t) ** 2;

/** A leg section from a (w0 wide) to b (w1 wide), its sides bowed out by bulge at the middle and meeting the round
 * ends along the section, so each end runs into the next section without a step. */
function limb(a, b, w0, w1, bulge) {
  const d = unit(sub(b, a)), n = [-d[1], d[0]], ang = Math.atan2(d[1], d[0]), N = 16, one = [], two = [];
  for (let i = 0; i <= N; i++) {
    const t = i / N, c = lerp(a, b, t), w = bulged(w0, w1, bulge, t) / 2;
    one.push(add(c, mul(n, w)));
    two.push(sub(c, mul(n, w)));
  }
  const end = (p, from, r) => {
    const out = [];
    for (let i = 1; i < 12; i++) { const t = from - (Math.PI * i) / 12; out.push([p[0] + r * Math.cos(t), p[1] + r * Math.sin(t)]); }
    return out;
  };
  return [...one, ...end(b, ang + Math.PI / 2, w1 / 2), ...two.reverse(), ...end(a, ang - Math.PI / 2, w0 / 2)];
}

/** A tapered section from a (w0 wide) to b (w1 wide), both ends rounded. */
function capsule(a, b, w0, w1) {
  const ang = Math.atan2(b[1] - a[1], b[0] - a[0]);
  const pts = [];
  for (let i = 0; i <= 10; i++) { const t = ang + Math.PI / 2 - (Math.PI * i) / 10; pts.push([b[0] + (w1 / 2) * Math.cos(t), b[1] + (w1 / 2) * Math.sin(t)]); }
  for (let i = 0; i <= 10; i++) { const t = ang - Math.PI / 2 - (Math.PI * i) / 10; pts.push([a[0] + (w0 / 2) * Math.cos(t), a[1] + (w0 / 2) * Math.sin(t)]); }
  return pts;
}

/** A smooth open curve through the points (centripetal Catmull-Rom). */
function catmull(points, n = 10) {
  const P = [sub(mul(points[0], 2), points[1]), ...points, sub(mul(points[points.length - 1], 2), points[points.length - 2])];
  const out = [];
  for (let i = 1; i < P.length - 2; i++) {
    const [p0, p1, p2, p3] = [P[i - 1], P[i], P[i + 1], P[i + 2]];
    const t0 = 0, t1 = t0 + Math.sqrt(Math.max(len(sub(p1, p0)), 1e-6)), t2 = t1 + Math.sqrt(Math.max(len(sub(p2, p1)), 1e-6)),
      t3 = t2 + Math.sqrt(Math.max(len(sub(p3, p2)), 1e-6));
    for (let k = 0; k < n; k++) {
      const t = t1 + ((t2 - t1) * k) / n;
      const a1 = add(mul(p0, (t1 - t) / (t1 - t0)), mul(p1, (t - t0) / (t1 - t0)));
      const a2 = add(mul(p1, (t2 - t) / (t2 - t1)), mul(p2, (t - t1) / (t2 - t1)));
      const a3 = add(mul(p2, (t3 - t) / (t3 - t2)), mul(p3, (t - t2) / (t3 - t2)));
      const b1 = add(mul(a1, (t2 - t) / (t2 - t0)), mul(a2, (t - t0) / (t2 - t0)));
      const b2 = add(mul(a2, (t3 - t) / (t3 - t1)), mul(a3, (t - t1) / (t3 - t1)));
      out.push(add(mul(b1, (t2 - t) / (t2 - t1)), mul(b2, (t - t1) / (t2 - t1))));
    }
  }
  out.push(points[points.length - 1]);
  return out;
}

/** A band along a smooth curve through the points, w0 wide at the first and w1 at the last, both ends rounded. */
function sweep(points, w0, w1) {
  const c = catmull(points);
  const left = [], right = [];
  c.forEach((p, i) => {
    const d = unit(sub(c[Math.min(c.length - 1, i + 1)], c[Math.max(0, i - 1)]));
    const w = (w0 + ((w1 - w0) * i) / (c.length - 1)) / 2;
    left.push([p[0] - d[1] * w, p[1] + d[0] * w]);
    right.push([p[0] + d[1] * w, p[1] - d[0] * w]);
  });
  const cap = (p, d, w) => {                                // a half circle round p, w across, bulging along d
    const ang = Math.atan2(d[1], d[0]), out = [];
    for (let i = 1; i < 8; i++) { const t = ang + Math.PI / 2 - (Math.PI * i) / 8; out.push([p[0] + (w / 2) * Math.cos(t), p[1] + (w / 2) * Math.sin(t)]); }
    return out;
  };
  const tip = c[c.length - 1], root = c[0];
  return [...left, ...cap(tip, unit(sub(tip, c[c.length - 2])), w1), ...right.reverse(), ...cap(root, unit(sub(root, c[1])), w0)];
}

// ------------------------------------------------------------------ the trunk
/** The trunk's corners and side points before the lean, and the frame its pivots are placed in. */
function frame(t) {
  const L = t.length, D = t.depth, i = t.inflate, r = t.round;
  const W = [0.8 * L, 1];                                   // the withers
  const R = [0, 1];                                         // the rump, on the topline
  const B = [0.97 * L, 1 - D];                              // the brisket
  const rear = D * (0.38 + 0.62 * i);                       // the rear's depth: a wedge's small rump to an oblong's
  const Q = [0.03 + 0.04 * (1 - i), 1 - rear];              // under the rump
  const bottom = (x) => {                                   // the underline at x, tucked up between
    const s = clamp((x - Q[0]) / (B[0] - Q[0]), 0, 1);
    return Q[1] + (B[1] - Q[1]) * s + t.tuck * 4 * s * (1 - s) * (1 - 0.6 * i);
  };
  const top = (x) => (x <= W[0] ? R[1] + (W[1] - R[1]) * clamp(x / W[0], 0, 1) : 1);
  return { L, D, i, r, W, R, B, Q, bottom, top };
}

/** A pivot's place in the trunk, (u, v), before the lean. */
const pivotAt = (f, u, v) => { const x = u * f.L; return [x, f.bottom(x) + v * (f.top(x) - f.bottom(x))]; };

function trunk(s, f) {
  const lean = rad(s.trunk.lean);                           // above 0, the rump drops: turn anticlockwise about the withers
  const tilt = (p) => rot(p, f.W, lean);
  const R = tilt(f.R), Q = tilt(f.Q), B = tilt(f.B), W = f.W;
  const na = rad(s.neck.angle);
  const dir = [Math.cos(na), Math.sin(na)], across = [Math.sin(na), -Math.cos(na)];
  const N = add(W, mul(dir, s.neck.length));                // the nape
  const T = add(N, mul(across, s.neck.thick));              // the throat, under the nape
  const C = tilt([f.L + s.trunk.chest, 1 - f.D * 0.45]);    // the point of the shoulder, the chest's front
  const U = tilt([0.45 * f.L, f.bottom(0.45 * f.L)]);       // the underline at the loin
  const P = tilt([-0.03 - 0.05 * f.i, (f.R[1] + f.Q[1]) / 2]);  // the rear, rounding out as it fills
  const back = tilt([0.4 * f.L, 1 - 0.01]);
  const crest = add(lerp(W, N, 0.5), mul(across, -0.04 * s.neck.length));
  const front = lerp(T, C, 0.5);
  const r = f.r;
  const poly = roundedPolygon(
    [R, W, N, T, B, Q],
    [back, crest, lerp(N, T, 0.5), lerp(front, C, 0.3), U, P],
    [0.03 + 0.12 * r, 0.12 + 0.1 * r, s.neck.thick * 0.3, s.neck.thick * 0.3, 0.05 + 0.14 * r, 0.03 + 0.15 * r * (0.4 + f.i)]);
  // the apex, where the head pivots: in from the middle of the neck's flat end (nape to throat) along its normal
  const apex = sub(lerp(N, T, 0.5), mul(dir, NECK_IN * s.neck.thick));
  return { poly, R, W, N, T, B, Q, C, U, tilt, apex, crest, back };
}

// ------------------------------------------------------------------ the legs
/** The joints of a leg from its pivot: [pivot, elbow or stifle, wrist or hock, foot], and how far short it is. */
function legJoints(leg, pivot, kind) {
  const footH = leg.pastern_w * 0.9;
  const foot = [pivot[0] + leg.stance, footH / 2];
  const pa = rad(leg.pastern_angle);
  const wrist = add(foot, mul([-Math.sin(pa), Math.cos(pa)], leg.pastern));
  const a = leg.upper, b = leg.lower;
  const d = sub(wrist, pivot), dist = len(d), dir = unit(d);
  if (dist >= a + b - 1e-6) {                               // too short: hangs straight, the foot in the air
    const mid = add(pivot, mul(dir, a)), end = add(pivot, mul(dir, a + b));
    const lift = foot[1] + (end[1] - wrist[1]);
    return { joints: [pivot, mid, end, add(end, sub(foot, wrist))], short: dist - (a + b), lift };
  }
  const cosA = clamp((a * a + dist * dist - b * b) / (2 * a * dist), -1, 1);
  const A = Math.acos(cosA);
  // the elbow bends back (clockwise of the line down, facing right); the stifle forward
  const sign = kind === 'fore' ? -1 : 1;
  const mid = add(pivot, mul(rot(dir, [0, 0], sign * A), a));
  return { joints: [pivot, mid, wrist, foot], short: 0, lift: 0 };
}

/** The foot's two end centres: its back sits flush with the back of the pastern, so a longer foot reaches only forward. */
function footEnds(leg, f) {
  const footH = leg.pastern_w * 0.9;
  const heel = add(f, [(footH - leg.pastern_w) / 2, 0]);
  return { heel, toe: add(heel, [Math.max(leg.foot - footH, 0), 0]), footH };
}

function legParts(leg, j, kind) {
  const [p, m, w, f] = j.joints, [b0, b1, b2] = BULGE[kind];
  const { heel, toe, footH } = footEnds(leg, f);
  return [
    limb(p, m, leg.upper_w, leg.lower_w * 1.05, b0),
    limb(m, w, leg.lower_w, leg.pastern_w * 1.05, b1),
    limb(w, f, leg.pastern_w, footH, b2),
    capsule(heel, toe, footH, footH * 0.95),
  ];
}

// ------------------------------------------------------------------ the tail
/** The tail's outline and its tip. */
function tail(t, root) {
  const ang = rad(t.angle), L = t.length, w = t.width;
  if (t.kind === 'curled') {                                // a ring over the back
    const r = L * 0.4, c = [root[0] + r * 0.4, root[1] + r * 1.05];
    const pts = [root];
    for (let k = 0; k < 8; k++) { const a = Math.PI * 1.25 - (Math.PI * 1.4 * k) / 7; pts.push([c[0] + r * Math.cos(a), c[1] + r * Math.sin(a)]); }
    return { poly: sweep(pts, w, w * 0.45), tip: pts[pts.length - 1], grip: along(pts, w, w * 0.45, 0.3) };
  }
  const tip = [root[0] - L * Math.cos(ang), root[1] + L * Math.sin(ang)];
  if (t.kind === 'bob') return { poly: capsule(root, tip, w, w * 0.8), tip, grip: along([root, tip], w, w * 0.8, 0.4) };
  const bend = t.kind === 'sickle' || t.kind === 'plume' ? 0.25 : -0.12;
  const mid = [(root[0] + tip[0]) / 2 - bend * L * Math.sin(ang) * 0.5, (root[1] + tip[1]) / 2 + bend * L * 0.5];
  const w1 = w * ({ plume: 0.8, otter: 0.3 }[t.kind] ?? 0.35);
  return { poly: sweep([root, mid, tip], w, w1), tip, grip: along([root, mid, tip], w, w1, 0.3) };
}

/** A width grip: the point on the upper edge of a band through the points (w0 to w1 wide) at a share of its length,
 * and the direction across the band there. */
function along(points, w0, w1, at) {
  const c = points.length > 2 ? catmull(points) : [points[0], points[1]];
  const i = Math.min(c.length - 2, Math.round(at * (c.length - 1)));
  const d = unit(sub(c[i + 1], c[i]));
  let n = [-d[1], d[0]];
  if (n[1] < 0) n = mul(n, -1);                             // the upper side
  const w = w0 + ((w1 - w0) * i) / (c.length - 1);
  return { point: add(c[i], mul(n, w / 2)), centre: c[i], axis: n };
}

// ------------------------------------------------------------------ the head
/** The head's mesh units to H, as the head looks (its researched length times how much larger it looks). */
const headScale = (ctx, size) => (ctx.headLengthCm * ctx.headSeen * size) / ctx.head.length / ctx.heightCm;

/** The head's pivot in the mesh's own units: the point that sits on the nape. */
function napeOf(h, hs = PIVOT) {
  const [tz] = h.nose_tip;
  return [h.back + hs.pivot_x * (tz - h.back), h.eye.centre[1] + hs.pivot_y * h.depth];
}

/** Where the head's pivot would sit with these values, the head held where it is now (in H): its reach on the head. */
function pivotSpot(s, ctx, N, vals) {
  const h = ctx.head, k = headScale(ctx, s.head.size);
  const now = napeOf(h, s.head), then = napeOf(h, { pivot_x: vals[0], pivot_y: vals[1] });
  return add(N, mul(rot(sub(then, now), [0, 0], rad(s.head.tilt)), k));
}

function head(s, ctx, N) {
  const h = ctx.head, k = headScale(ctx, s.head.size), nape = napeOf(h, s.head), tilt = rad(s.head.tilt);
  const place = (poly) => poly.map(([z, y]) => rot([N[0] + (z - nape[0]) * k, N[1] + (y - nape[1]) * k], N, tilt));
  const [cz, cy] = h.eye.centre, ec = place([[cz, cy]])[0], er = h.eye.radius * k;
  const eye = [];
  for (let a = 0; a < 20; a++) eye.push([ec[0] + er * Math.cos((a * Math.PI) / 10), ec[1] + er * Math.sin((a * Math.PI) / 10)]);
  return {
    parts: [['head', place(h.outline)], ...h.ears.map((e) => ['ear', place(e)]), ...h.nose.map((n) => ['dark', place(n)]), ['dark', eye]],
    nose: place([h.nose_tip])[0],
    eye: ec,
  };
}

// ------------------------------------------------------------------ the dog
/** The side view: parts back to front as [part, polygon] (far, body, head, ear, dark), in H; the joints; and
 * any problems (a leg that does not reach the ground). */
function build(s, ctx) {
  const f = frame(s.trunk);
  const tr = trunk(s, f);
  const pivots = { fore: tr.tilt(pivotAt(f, s.fore.u, s.fore.v)), hind: tr.tilt(pivotAt(f, s.hind.u, s.hind.v)) };
  const legs = { fore: legJoints(s.fore, pivots.fore, 'fore'), hind: legJoints(s.hind, pivots.hind, 'hind') };
  const far = (dx) => (poly) => poly.map(([x, y]) => [x + dx, y]);
  const parts = [];
  const root = tr.tilt([0.03, 1 - 0.04]);
  const tl = tail(s.tail, root);
  parts.push(['body', tl.poly]);
  const near = { fore: legParts(s.fore, legs.fore, 'fore'), hind: legParts(s.hind, legs.hind, 'hind') };
  const away = { fore: near.fore.map(far(-0.035 * f.L)), hind: near.hind.map(far(0.03 * f.L)) };   // the far pair, just behind the near
  away.fore.forEach((p) => parts.push(['far', p]));
  away.hind.forEach((p) => parts.push(['far', p]));
  parts.push(['body', tr.poly]);
  near.hind.forEach((p) => parts.push(['body', p]));
  near.fore.forEach((p) => parts.push(['body', p]));
  const hd = ctx && ctx.head ? head(s, ctx, tr.apex) : null;
  if (hd) parts.push(...hd.parts);
  const problems = [];
  for (const k of ['fore', 'hind'])
    if (legs[k].short > 1e-4) problems.push({ leg: k, short: legs[k].short, text: `${GROUPS[k]} is ${legs[k].short.toFixed(3)} H too short to reach the ground` });
  const toe = (k) => footEnds(s[k], legs[k].joints[3]).toe;
  // width grips: on each leg section's edge a third of the way down, the fore leg's front, the hind leg's back
  const grips = {};
  for (const k of ['fore', 'hind']) {
    const j = legs[k].joints, side = k === 'fore' ? 1 : -1, leg = s[k], footH = leg.pastern_w * 0.9;
    const sections = [['upper_w', j[0], j[1], leg.upper_w, leg.lower_w * 1.05], ['lower_w', j[1], j[2], leg.lower_w, leg.pastern_w * 1.05],
      ['pastern_w', j[2], j[3], leg.pastern_w, footH]];
    sections.forEach(([key, a, b, w0, w1], i) => {
      const d = unit(sub(b, a));
      let n = [-d[1], d[0]];
      if (n[0] * side < 0) n = mul(n, -1);
      const t = key === 'pastern_w' ? 0.4 : 0.35, w = bulged(w0, w1, BULGE[k][i], t);
      grips[`${k}-${key}`] = { point: add(lerp(a, b, t), mul(n, w / 2)), centre: lerp(a, b, t), axis: n };
    });
  }
  grips.tail = tl.grip;
  {                                                          // the neck's length: an arrow along the neck's top line,
    // always upright, a slider: up the longer, one for one with the pointer's height (the point it moves is the
    // withers raised by the neck's length), whatever the neck's angle. Drawn at the furthest point of the neck's top
    // line up to its middle, or failing it of the back just behind the withers, that the head leaves clear (a level
    // neck can lie wholly under a big head), so it reads as the neck's and never as the head's
    const along = (t) => add(add(mul(tr.W, (1 - t) ** 2), mul(tr.crest, 2 * t * (1 - t))), mul(tr.N, t * t));
    const behind = (u) => add(add(mul(tr.R, (1 - u) ** 2), mul(tr.back, 2 * u * (1 - u))), mul(tr.W, u * u));
    const axis = [0, 1], half = 0.035;
    const headLine = hd ? hd.parts[0][1] : null;
    const covered = (q) => {                                   // inside the head's outline (even-odd)
      if (!headLine) return false;
      let c = false;
      for (let i = 0, j = headLine.length - 1; i < headLine.length; j = i++) {
        const [xi, yi] = headLine[i], [xj, yj] = headLine[j];
        if ((yi > q[1]) !== (yj > q[1]) && q[0] < ((xj - xi) * (q[1] - yi)) / (yj - yi) + xi) c = !c;
      }
      return c;
    };
    const clear = (q) => !covered(q) && !covered(add(q, mul(axis, half))) && !covered(sub(q, mul(axis, half)));
    const spots = [...[0.5, 0.42, 0.34, 0.26, 0.18, 0.1].map(along), ...[0.97, 0.92, 0.86, 0.8, 0.74, 0.68, 0.6, 0.5].map(behind)];
    grips.neck = { point: [tr.W[0], tr.W[1] + s.neck.length], centre: spots.find(clear) ?? along(0.5), axis };
  }
  {                                                          // roundness, for every corner: a shape handle in the
    // trunk's middle, a corner that rounds with the value, slid sideways along a level track centred there:
    // to the right the rounder
    const x = 0.5 * f.L, centre = tr.tilt([x, (f.top(x) + f.bottom(x)) / 2]);
    const axis = [1, 0];
    grips.round = { point: add(centre, mul(axis, 0.3 * (s.trunk.round - 0.5))), centre, axis };
    // wedge to oblong: a shape handle just above the back at the trunk's middle; a slider, to the right the fuller
    const over = tr.tilt([x, f.top(x) + 0.08]), across = [1, 0];
    grips.inflate = { point: add(over, mul(across, 0.3 * s.trunk.inflate)), centre: over, axis: across };
  }
  // the tail's kind, a shape handle just above the tail: over the middle of its reach, clear of its highest point
  {
    const xs = tl.poly.map((q) => q[0]), top = Math.max(...tl.poly.map((q) => q[1]));
    grips.tailKind = { point: [(Math.min(...xs) + Math.max(...xs)) / 2, top + 0.08], axis: [1, 0] };
  }
  const anchors = { rump: tr.R, underRump: tr.Q, loin: tr.U, brisket: tr.B, chest: tr.C, nape: tr.apex, throat: tr.T,
    nose: hd ? hd.nose : null, eye: hd ? hd.eye : null, tailTip: tl.tip, foreToe: toe('fore'), hindToe: toe('hind') };
  // which outlines are which, front to back, for finding what was pressed: a leg's near and far sections, the tail
  const regions = { fore: [...near.fore, ...away.fore], hind: [...near.hind, ...away.hind], tail: [tl.poly], trunk: [tr.poly] };
  return { parts, pivots, joints: { fore: legs.fore.joints, hind: legs.hind.joints }, nape: tr.apex, withers: tr.W, anchors,
    grips, regions, problems, frame: f };
}

// ------------------------------------------------------------------ handles: parameters set by dragging a point
/** Every point of the drawing that can be dragged, and the parameters it sets. A parameter named here is set on the
 * drawing; the tail's kind is too, by its own slider of steps (grips.tailKind), as it is no number. A handle with an
 * axis (a grip) moves along it: the widths, across their section from its centre line, the roundness diagonally and
 * wedge to oblong sideways from above the back; a grip with a glyph is drawn as a small picture of its value. `at` is the point the drag moves, `shown`
 * where the handle is drawn when that differs. */
const HANDLES = [
  { id: 'rump', group: 'trunk', label: 'Rump: the lean', params: [['trunk', 'lean']], at: (b) => b.anchors.rump },
  { id: 'inflate', group: 'trunk', label: 'Wedge to oblong: press for the two shapes and a slider between', params: [['trunk', 'inflate']], at: (b) => b.grips.inflate.point, shown: (b) => b.grips.inflate.centre, axis: (b) => b.grips.inflate.axis, glyph: 'inflate' },
  { id: 'loin', group: 'trunk', label: 'Loin: the tuck-up', params: [['trunk', 'tuck']], at: (b) => b.anchors.loin },
  { id: 'brisket', group: 'trunk', label: 'Brisket: length and depth', params: [['trunk', 'length'], ['trunk', 'depth']], at: (b) => b.anchors.brisket },
  { id: 'chest', group: 'trunk', label: 'Point of the shoulder: the forechest', params: [['trunk', 'chest']], at: (b) => b.anchors.chest },
  { id: 'round', group: 'trunk', label: 'Roundness of every corner: slide right for rounder', params: [['trunk', 'round']], at: (b) => b.grips.round.point, axis: (b) => b.grips.round.axis, glyph: 'round' },
  { id: 'neck-length', group: 'neck', label: 'Neck length: up the longer', params: [['neck', 'length']], at: (b) => b.grips.neck.point, shown: (b) => b.grips.neck.centre, axis: (b) => b.grips.neck.axis },
  { id: 'head-swing', group: 'neck', label: 'Head: swing it up or down about the withers (the neck\'s angle)', params: [['neck', 'angle']], at: (b) => b.anchors.eye, head: true },
  { id: 'head-pivot', group: 'head', label: 'Head pivot: slide the head over the neck\'s apex, choosing the point it turns about', params: [['head', 'pivot_x'], ['head', 'pivot_y']], at: (b) => b.anchors.eye, shown: (b) => b.anchors.nape, head: true, pivot: true },
  { id: 'throat', group: 'neck', label: 'Throat: neck thickness', params: [['neck', 'thick']], at: (b) => b.anchors.throat },
  { id: 'nose', group: 'head', label: 'Nose: head size and tilt', params: [['head', 'size'], ['head', 'tilt']], at: (b) => b.anchors.nose, head: true },
  ...['fore', 'hind'].flatMap((k) => {
    const [mid, low] = k === 'fore' ? ['Elbow', 'Wrist'] : ['Stifle', 'Hock'];
    return [
      { id: `${k}-pivot`, group: k, label: 'Pivot: where the leg hangs from the trunk', params: [[k, 'u'], [k, 'v']], at: (b) => b.joints[k][0] },
      { id: `${k}-mid`, group: k, label: `${mid}: the two upper sections' lengths`, params: [[k, 'upper'], [k, 'lower']], at: (b) => b.joints[k][1] },
      { id: `${k}-low`, group: k, label: `${low}: ${k === 'fore' ? 'pastern' : 'hock'} length and slope`, params: [[k, 'pastern'], [k, 'pastern_angle']], at: (b) => b.joints[k][2] },
      { id: `${k}-foot`, group: k, label: 'Foot: where it stands', params: [[k, 'stance']], at: (b) => b.joints[k][3] },
      { id: `${k}-toe`, group: k, label: 'Toe: the foot\'s length', params: [[k, 'foot']], at: (b) => b.anchors[`${k}Toe`] },
      ...[['upper_w', k === 'fore' ? 'Upper arm' : 'Thigh'], ['lower_w', k === 'fore' ? 'Forearm' : 'Second thigh'],
        ['pastern_w', k === 'fore' ? 'Pastern' : 'Hock']].map(([key, name]) => ({
        id: `${k}-${key}`, group: k, label: `${name} width`, params: [[k, key]],
        at: (b) => b.grips[`${k}-${key}`].point, shown: (b) => b.grips[`${k}-${key}`].centre, axis: (b) => b.grips[`${k}-${key}`].axis })),
    ];
  }),
  { id: 'tail', group: 'tail', label: 'Tail tip: angle and length', params: [['tail', 'angle'], ['tail', 'length']], at: (b) => b.anchors.tailTip },
  { id: 'tail-width', group: 'tail', label: 'Tail width', params: [['tail', 'width']], at: (b) => b.grips.tail.point, shown: (b) => b.grips.tail.centre, axis: (b) => b.grips.tail.axis },
];
const SPEC = Object.fromEntries(PARAMS.map((p) => [`${p[0]}.${p[1]}`, p]));

/** The handles of a built shape, each with its point; the nose only when the head was drawn. */
/** A width grip is drawn on its section's centre line (`point`) but follows the section's edge (`anchor`), which is
 * what dragging moves: drag from where it was grabbed, and the edge goes as far. */
function handles(built) {
  return HANDLES.filter((h) => h.at(built)).map(({ at, axis, shown, ...h }) => ({
    ...h, point: shown ? shown(built) : at(built), anchor: at(built), ...(axis ? { axis: axis(built) } : {}),
  }));
}

/** Where a handle can go within its parameters' ranges, with every other value as it is. One parameter: the path its
 * point takes from the parameter's least to its greatest, and those two ends. Two: the outline of the region it can
 * reach, and the two paths through where it is now (one parameter changing, the other held). */
function handleRange(s, ctx, id, n = 24) {
  const h = HANDLES.find((x) => x.id === id);
  if (!h) throw new Error(`no handle ${id}`);
  const c = h.head ? ctx : null, t = JSON.parse(JSON.stringify(s));
  const specs = h.params.map(([g, k]) => SPEC[`${g}.${k}`]);
  const now = h.params.map(([g, k]) => s[g][k]);
  const N = h.pivot ? trunk(s, frame(s.trunk)).apex : null;  // the pivot: where it can go in the head, held still
  const at = h.pivot ? (vals) => pivotSpot(s, c, N, vals)
    : (vals) => { h.params.forEach(([g, k], i) => { t[g][k] = vals[i]; }); return h.at(build(t, c)); };
  const run = (i, from, to, other) => Array.from({ length: n }, (_, j) => {
    const v = from + ((to - from) * j) / (n - 1);
    return at(i === 0 ? [v, ...other] : [other[0], v]);
  });
  const [a, b] = specs;
  if (!b) {
    const path = run(0, a[3], a[4], []);
    return { outline: null, paths: [path], ends: [path[0], path[path.length - 1]] };
  }
  const outline = [...run(0, a[3], a[4], [b[3]]), ...run(1, b[3], b[4], [a[4]]), ...run(0, a[4], a[3], [b[4]]), ...run(1, b[4], b[3], [a[3]])];
  return { outline, paths: [run(0, a[3], a[4], [now[1]]), run(1, b[3], b[4], [now[0]])], ends: null };
}

/** Drag a handle to a target point: the shape's parameters for that handle are solved so the handle lands as near the
 * target as their ranges allow (damped least squares on the drawing itself, so any handle works the same way). The
 * shape is changed in place and returned. */
function dragHandle(s, ctx, id, target, iterations = 12) {
  const h = HANDLES.find((x) => x.id === id);
  if (!h) throw new Error(`no handle ${id}`);
  const c = h.head ? ctx : null;
  const specs = h.params.map(([g, k]) => SPEC[`${g}.${k}`]);
  // a grip counts only its travel along its axis (a width can shift its section a little across the drawing)
  const ax = h.axis ? h.axis(build(s, c)) : null;
  const miss = (q) => (ax ? [((target[0] - q[0]) * ax[0] + (target[1] - q[1]) * ax[1]) * ax[0],
    ((target[0] - q[0]) * ax[0] + (target[1] - q[1]) * ax[1]) * ax[1]] : sub(target, q));
  const get = () => h.params.map(([g, k]) => s[g][k]);
  const set = (x) => h.params.forEach(([g, k], i) => { s[g][k] = clamp(x[i], specs[i][3], specs[i][4]); });
  const at = () => h.at(build(s, c));
  let x = get(), p = at();
  for (let it = 0; it < iterations; it++) {
    const r = miss(p);
    if (len(r) < 1e-5) break;
    const J = specs.map((sp, i) => {                         // each parameter's pull on the point, by a small step
      const d = (sp[4] - sp[3]) * 1e-4, y = x.slice();
      y[i] = x[i] + (x[i] + d <= sp[4] ? d : -d);
      set(y);
      const q = at();
      set(x);
      const dq = mul(sub(q, p), 1 / (y[i] - x[i]));
      return ax ? mul(ax, dq[0] * ax[0] + dq[1] * ax[1]) : dq;
    });
    let step;
    if (J.length === 1) {
      const jj = J[0][0] ** 2 + J[0][1] ** 2;
      step = [jj > 1e-12 ? (J[0][0] * r[0] + J[0][1] * r[1]) / jj : 0];
    } else {                                                 // (JtJ + l I) step = Jt r, scaled per parameter
      const a = J[0][0] ** 2 + J[0][1] ** 2, d = J[1][0] ** 2 + J[1][1] ** 2, b = J[0][0] * J[1][0] + J[0][1] * J[1][1];
      const l = 1e-6 * (a + d) + 1e-12;
      const g0 = J[0][0] * r[0] + J[0][1] * r[1], g1 = J[1][0] * r[0] + J[1][1] * r[1];
      const det = (a + l) * (d + l) - b * b;
      step = det > 1e-18 ? [((d + l) * g0 - b * g1) / det, ((a + l) * g1 - b * g0) / det] : [0, 0];
    }
    const before = len(r);
    let t = 1, tried = 0;
    for (; tried < 6; tried++, t /= 2) {                     // a shorter step when the full one overshoots
      set(x.map((v, i) => v + t * step[i]));
      const q = at();
      if (len(miss(q)) < before) { p = q; break; }
    }
    if (tried === 6) { set(x); break; }
    x = get();
  }
  h.params.forEach(([g, k], i) => { s[g][k] = r4(clamp(s[g][k], specs[i][3], specs[i][4])); });
  return s;
}

/** The leg's upper sections stretched or shrunk together, keeping their ratio, so the foot just reaches the ground
 * with the given bend (the straight-line reach as a share of the two sections' length). */
function fitLeg(s, which, bend) {
  const f = frame(s.trunk), tr = trunk(s, f);
  const leg = s[which], pivot = tr.tilt(pivotAt(f, leg.u, leg.v));
  const pa = rad(leg.pastern_angle);
  const foot = [pivot[0] + leg.stance, (leg.pastern_w * 0.9) / 2];
  const wrist = add(foot, mul([-Math.sin(pa), Math.cos(pa)], leg.pastern));
  const need = len(sub(wrist, pivot)) / bend, sum = leg.upper + leg.lower;
  leg.upper = +((leg.upper * need) / sum).toFixed(4);
  leg.lower = +((leg.lower * need) / sum).toFixed(4);
  return s;
}

// ------------------------------------------------------------------ a breed's starting shape
const INFLATE = { deep_lean: 0.1, standard: 0.35, compact: 0.5, long_low: 0.8, broad_heavy: 0.85, fluffy_round: 0.95 };
const ROUND = { deep_lean: 0.25, standard: 0.4, compact: 0.6, long_low: 0.45, broad_heavy: 0.55, fluffy_round: 0.95 };
const r4 = (v) => +v.toFixed(4);

/** The shape a breed starts from, from its fitted proportions (data/breeds/dog_body_proportions.json) and head.
 * From the photographs (blended with similar breeds): the body's depth, tuck-up and lean, where each foot stands
 * (the fore against the chest, which places the fore leg's pivot above it; the hind against the rump), the
 * forechest, the head's carriage and tilt (which set the neck), the tail. From the angulation: the hind leg's bend at
 * the stifle and the hock's slope. From the leg's length (the brisket's height): the pastern and the hock. */
function defaults(fit, ctx) {
  const L = fit.body_length, D = fit.withers - fit.brisket, torso = fit.torso;
  const stocky = { stocky: 1.25, standard: 1.0, slim: 0.85 }[fit.build] ?? 1;
  const lw = fit.leg_width * stocky;
  const legs = { short: 0.9, medium: 1.0, long: 1.05 }[fit.legs] ?? 1;
  const ang = clamp(fit.hind_angulation, -0.1, 0.3);
  const chest = clamp(0.05 + ((fit.forechest ?? 0.093) - 0.093) * 0.5, -0.05, 0.25);
  const foreFoot = L + chest + (fit.fore_foot ?? -0.18);           // the fore foot's x, behind the chest's front
  const s = {
    schema: SCHEMA,
    size: { height: +(Math.round(clamp(fit.height_cm, 10, 110) * 2) / 2).toFixed(1) },
    trunk: { length: r4(L), depth: r4(D), inflate: INFLATE[torso] ?? 0.35, tuck: r4(clamp(fit.loin - fit.brisket, 0, 0.35)),
      lean: r4((Math.atan2(fit.withers - fit.croup, 0.8 * L) * 180) / Math.PI), round: ROUND[torso] ?? 0.4, chest: r4(chest) },
    neck: { angle: 50, length: 0.3, thick: 0.25 },
    head: { size: 1, tilt: r4(clamp(fit.head_tilt ?? 0, -45, 45)), ...PIVOT },
    fore: { u: 0.88, v: 0.4, upper: 0.2, upper_w: r4(lw * 1.8), lower: 0.3, lower_w: r4(lw * 1.15),
      pastern: r4(clamp(0.22 * fit.brisket * legs, 0.03, 0.16)), pastern_w: r4(lw * 0.95), pastern_angle: 12,
      foot: r4(lw * 1.5), stance: -0.07 },
    hind: { u: 0.1, v: 0.6, upper: 0.3, upper_w: r4(lw * 2.7), lower: 0.3, lower_w: r4(lw * 1.45),
      pastern: r4(Math.max(clamp(0.58 * fit.brisket * legs, 0.06, 0.34), lw * 0.6)), pastern_w: r4(lw * 0.95),
      pastern_angle: r4(clamp(2 + 40 * ang, -5, 16)), foot: r4(lw * 1.5), stance: 0 },
    tail: { kind: fit.tail.kind, angle: r4(fit.tail.angle), length: r4(fit.tail.length), width: r4(fit.tail.thickness) },
  };
  // the fore leg's pivot above and a little ahead of its foot, kept well inside the chest; each foot where the
  // photograph puts it (the hind no further back than a show stance)
  const f = frame(s.trunk), tilt = (p) => rot(p, f.W, rad(s.trunk.lean));
  s.fore.u = r4(clamp((foreFoot + 0.07) / L, 0.6, 0.9));
  const shoulder = tilt(pivotAt(f, s.fore.u, s.fore.v));
  s.fore.stance = r4(clamp(foreFoot - shoulder[0], -0.25, 0.1));
  const hip = tilt(pivotAt(f, s.hind.u, s.hind.v));
  s.hind.stance = r4(clamp((fit.hind_foot ?? 0.05) - 0.03 - hip[0], -0.3, 0.15));
  if (ctx && ctx.head) {                                    // the neck from the withers to where the head was carried
    const h = ctx.head, k = headScale(ctx, 1), [tz, ty] = h.nose_tip;
    const nose = [L + fit.nose[0], fit.nose[1]], nape = napeOf(h, s.head);
    const back = rot([(nape[0] - tz) * k, (nape[1] - ty) * k], [0, 0], rad(s.head.tilt));
    const want = add(nose, back), W = [0.8 * L, 1];
    s.neck.thick = r4(clamp(h.depth * k * 0.55, 0.1, 0.6));
    // the head pivots in from the middle of the neck's flat end: in the neck's own frame that point is NECK_IN
    // thicknesses short of the nape along the neck and half a thickness across it, so the neck that puts it there is exact
    const t = s.neck.thick, v = sub(want, W), c = t / 2, a = Math.sqrt(Math.max(len(v) ** 2 - c * c, 1e-9));
    s.neck.angle = r4(clamp(((Math.atan2(v[1], v[0]) + Math.atan2(c, a)) * 180) / Math.PI, 5, 88));
    s.neck.length = r4(clamp(a + NECK_IN * t, 0.12, 0.8));
  }
  fitLeg(s, 'fore', 0.97);
  fitLeg(s, 'hind', clamp(0.94 - 1.2 * ang, 0.75, 0.95));    // the more angulated, the deeper the stifle bends
  return s;
}

// ------------------------------------------------------------------ checking a shape someone sends
/** The problems with a shape: unknown or missing parameters, values out of range. Empty when it is good. */
function validate(s) {
  const bad = [];
  if (!s || typeof s !== 'object') return ['not an object'];
  if (s.schema !== SCHEMA) bad.push(`schema is not ${SCHEMA}`);
  for (const [g, k, , lo, hi] of PARAMS) {
    const v = s[g] && s[g][k];
    if (typeof v !== 'number' || !Number.isFinite(v)) bad.push(`${g}.${k} missing`);
    else if (v < lo - 1e-9 || v > hi + 1e-9) bad.push(`${g}.${k} ${v} outside ${lo} to ${hi}`);
  }
  if (!s.tail || !TAILS.includes(s.tail.kind)) bad.push('tail.kind unknown');
  return bad;
}

// ------------------------------------------------------------------ the height scale
/** Where the body meets the legs, in H: the brisket (the chest's floor, where the fore leg leaves the body) and the
 * loin (the underline at the tuck-up, where the hind leg leaves it). */
function levels(built) {
  return { brisket: built.anchors.brisket[1], loin: built.anchors.loin[1] };
}

const LEVEL = { brisket: 'depth', loin: 'tuck' };
/** The brisket or the loin moved to height y (in H), by the body's depth or its tuck-up, and both legs refitted so
 * their feet stay on the ground: each leg keeps its bend, its pastern (or hock) scaled with the pivot's height. */
function setLevel(s, ctx, which, y) {
  const key = LEVEL[which], spec = PARAMS.find((p) => p[0] === 'trunk' && p[1] === key);
  const at = (v) => {
    const t = structuredClone(s);
    t.trunk[key] = v;
    return levels(build(t, ctx))[which];
  };
  // the level falls as the depth grows and rises as the tuck-up does: bisect within the range
  let lo = spec[3], hi = spec[4];
  const rising = at(hi) > at(lo);
  for (let i = 0; i < 40; i++) {
    const mid = (lo + hi) / 2;
    if ((at(mid) < y) === rising) lo = mid;
    else hi = mid;
  }
  const out = structuredClone(s);
  out.trunk[key] = r4((lo + hi) / 2);
  return keepGrounded(s, out, ctx);
}

/** after: before with its trunk changed; each leg's pastern scaled with its pivot's height and its two upper sections
 * fitted, with the bend they had, so the foot stands on the ground as it did. */
function keepGrounded(before, after, ctx) {
  const b0 = build(before, ctx), b1 = build(after, ctx);
  for (const k of ['fore', 'hind']) {
    const j = b0.joints[k], h0 = j[0][1], h1 = b1.joints[k][0][1];
    const leg = after[k], spec = (key) => PARAMS.find((p) => p[0] === k && p[1] === key);
    const bend = clamp(len(sub(j[2], j[0])) / Math.max(before[k].upper + before[k].lower, 1e-6), 0.3, 1);
    const ps = spec('pastern');
    leg.pastern = r4(clamp(leg.pastern * (h1 / Math.max(h0, 1e-6)), ps[3], ps[4]));
    fitLeg(after, k, bend);
    for (const key of ['upper', 'lower']) leg[key] = r4(clamp(leg[key], spec(key)[3], spec(key)[4]));
  }
  return after;
}

export { SCHEMA, PARAMS, GROUPS, TAILS, HANDLES, build, defaults, fitLeg, validate, frame, pivotAt, rot, headScale, handles, handleRange, dragHandle, levels, setLevel };
