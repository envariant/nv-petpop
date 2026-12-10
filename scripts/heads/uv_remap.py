"""A head's UVs moved onto its own vector map (decision 189), and its colour resampled onto them.

The layout, in the map's frame (vector_maps.layout), is moved so that every region's border lies on its spline and
the island's rim on its superellipse; every move is small, since the map was drawn from this layout:
  - border vertices are placed in order along their spline, each the nearest the curve allows while staying further
    along it than the one before (ordered nearest points, `snap`); arc length is no guide, since a border of quads
    steps where the spline runs smooth and the two lengths part;
  - central regions match their left and right arcs (axis crossing to axis crossing) to the spline's halves; paired
    regions start above their centre, the right one mirrored onto the left;
  - where two regions meet, the one stacked higher (vector_maps.ORDER) places the shared border;
  - the rim is placed in order round the superellipse from its top: along rays from the centre an overhang (a tab of
    layout over a notch) would cross itself;
  - a border place at or past the rim is let go (pulled in, it would pinch the face against the rim), and so is
    every corner of a triangle pinned at all three corners whose places would turn it over or flatten it;
  - the pins then move from the layout to their places in steps, the free vertices relaxing after each by SLIM
    (symmetric Dirichlet against the head's own triangles), every move cut short before a triangle turns over; a step
    that stalls is halved, and only then are the blocking triangles' pins let go (a few at most);
  - the texture square holds every breed alike: UV = 0.5 + p / (2 * EXT) * (1 - 2 * MARGIN), so the eye-line is one
    line in UV and the axis is u = 0.5.
"""
from __future__ import annotations

import time
from typing import Any, Callable

import numpy as np
from scipy import ndimage, sparse
from scipy.sparse.linalg import spsolve

import vector_maps as V

EXT = 0.74            # half the texture square, in the map's frame (the widest island is 0.72 across, the deepest 0.66)
MARGIN = 16 / 2048    # the bake margin, as a share of the square
BUDGET = 3000         # SLIM iterations at most, before a head is given up as too slow


class TooSlow(Exception):
    pass


class Fold(ValueError):
    """The pins could not reach their places without turning a triangle over."""


# ---------------------------------------------------------------------------------------------------------- borders

def frac(p: np.ndarray) -> np.ndarray:
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    return d / max(d[-1], 1e-12)


def along(path: np.ndarray, f) -> np.ndarray:
    """Points at arc-length fractions f along a polyline."""
    t = frac(path)
    return np.c_[np.interp(f, t, path[:, 0]), np.interp(f, t, path[:, 1])]


def snap(path: np.ndarray, P: np.ndarray, step: float = 0.25) -> np.ndarray:
    """Places on an open polyline for the points P, kept in their order: each the nearest the polyline allows while
    further along it than the one before (dynamic programming over its samples, the total distance least). Each step
    along is at least `step` of an even share of the samples per point, so neighbours never land on one place."""
    path = along(path, np.linspace(0, 1, max(4 * len(P), len(path))))
    N, M = len(P), len(path)
    s = max(1, int(step * M / N))
    if M < s * (N - 1) + 1:
        s = max(1, (M - 1) // max(N - 1, 1))
    D = np.linalg.norm(P[:, None, :] - path[None, :, :], axis=2)
    cost = D[0].copy()
    back = np.zeros((N, M), dtype=np.int32)
    ar = np.arange(M)
    for i in range(1, N):
        m = np.minimum.accumulate(cost)
        arg = np.maximum.accumulate(np.where(cost == m, ar, 0))
        prev = np.full(M, np.inf)
        prev[s:] = m[:-s]
        back[i, s:] = arg[:-s]
        cost = D[i] + prev
    j = np.empty(N, dtype=int)
    j[-1] = int(np.argmin(cost))
    for i in range(N - 1, 0, -1):
        j[i - 1] = back[i, j[i]]
    return path[j]


def place_central(xy: np.ndarray, ids: list[int], nodes: np.ndarray) -> dict[int, np.ndarray]:
    """Places for a central region's border (anticlockwise ids, first repeated last): its left arc (top crossing to
    bottom crossing) on the spline's left half (node 0 to node N / 2), its right arc on the right half."""
    p = xy[ids]
    cuts = V.axis_cuts(p)
    if len(cuts) < 2:
        return {}
    top, bot = max(cuts, key=lambda c: c[2]), min(cuts, key=lambda c: c[2])
    n, per = len(nodes), 32
    dense = V.curve(nodes, per=per)
    halves = {(top, bot): dense[: n // 2 * per + 1], (bot, top): dense[n // 2 * per:]}
    q = ids[:-1]
    m = len(q)
    out = {}
    for (c0, c1), half in halves.items():
        idx = [(c0[0] + 1 + j) % m for j in range((c1[0] - c0[0]) % m)]
        vs = [q[i] for i in idx]
        out.update(zip(vs, snap(half, xy[vs])))
    return out


def place_paired(xy: np.ndarray, ids: list[int], nodes: np.ndarray, mirror: bool) -> dict[int, np.ndarray]:
    """Places for one of a pair (anticlockwise ids, first repeated last): mirrored onto the left if it is the right
    one, started above its centre, clockwise, onto the spline from node 0."""
    s = np.array([-1.0, 1.0]) if mirror else np.array([1.0, 1.0])
    q = ids[:-1]
    if mirror:
        q = q[::-1]   # mirroring turns anticlockwise to clockwise; reversed, it is anticlockwise again
    q = q[::-1]       # clockwise
    d = xy[q] * s - (xy[q] * s).mean(0)
    i = int(np.argmin(np.abs(np.arctan2(d[:, 0], d[:, 1])) + 10 * (d[:, 1] < 0)))
    q = q[i:] + q[:i]
    return dict(zip(q, snap(V.curve(nodes, per=32), xy[q] * s) * s))


def place_rim(xy: np.ndarray, rim: list[int], se: dict[str, float]) -> dict[int, np.ndarray]:
    """Places for the island's rim (anticlockwise ids, not closed) in order round the superellipse from its top."""
    d = xy[rim] - [0.0, se["c"]]
    i0 = int(np.argmin(np.abs(np.arctan2(d[:, 0], d[:, 1])) + 10 * (d[:, 1] < 0)))
    ids = rim[i0:] + rim[:i0]
    ring = V.superellipse(se, 4096)
    return dict(zip(ids, snap(np.vstack([ring, ring[:1]]), xy[ids])))


# ----------------------------------------------------------------------------------------------------------- solver

def signed(p: np.ndarray, tris: np.ndarray) -> np.ndarray:
    a, b, c = p[tris[:, 0]], p[tris[:, 1]], p[tris[:, 2]]
    return 0.5 * ((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))


def svd2(J: np.ndarray):
    """Closed-form SVD of many 2x2 matrices with positive determinant: J = Rot(phi) diag(s1, s2) Rot(theta)."""
    a, b, c, d = J[:, 0, 0], J[:, 0, 1], J[:, 1, 0], J[:, 1, 1]
    E, F, G, H = (a + d) / 2, (a - d) / 2, (c + b) / 2, (c - b) / 2
    Q, R = np.hypot(E, H), np.hypot(F, G)
    a1, a2 = np.arctan2(G, F), np.arctan2(H, E)
    return Q + R, Q - R, (a2 + a1) / 2, a2   # s1, s2, phi (U's angle), the closest rotation's angle


def max_step(X: np.ndarray, D: np.ndarray, tris: np.ndarray, sgn: float, keep: float = 0.8, per: bool = False):
    """The largest t in (0, 1] for which X + t D turns no triangle over (keep of the way to the first that would)."""
    a, b, c = tris.T
    e1, e2, f1, f2 = X[b] - X[a], X[c] - X[a], D[b] - D[a], D[c] - D[a]
    def cr(p, q):
        return p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0]
    A0, A1, A2 = sgn * cr(e1, e2), sgn * (cr(e1, f2) + cr(f1, e2)), sgn * cr(f1, f2)
    t = np.full(len(tris), np.inf)
    lin = np.abs(A2) < 1e-20
    with np.errstate(divide="ignore", invalid="ignore"):
        r = -A0 / A1
        t[lin & (r > 0)] = r[lin & (r > 0)]
        disc = A1 * A1 - 4 * A2 * A0
        ok = ~lin & (disc >= 0)
        sq = np.sqrt(np.where(ok, disc, 0))
        for r in ((-A1 - sq) / (2 * A2), (-A1 + sq) / (2 * A2)):
            m = ok & (r > 0)
            t[m] = np.minimum(t[m], r[m])
    return t if per else float(min(1.0, keep * t.min()))


def progressive(ref: np.ndarray, tris: np.ndarray, target: dict[int, np.ndarray], sgn: float, hold=(),
                steps: int = 24, iters: int = 3, cap: float = 0.02, grow: int = 3, polish: int = 60,
                budget: int = BUDGET, say: Callable[[str], None] = print) -> tuple[np.ndarray, dict[str, Any]]:
    """Move the pinned UVs from the layout (ref) to their places in steps, the free ones relaxing by SLIM after each,
    every move cut short before a triangle turns over. Returns the layout and how it went."""
    n, T = len(ref), len(tris)
    fixed = np.zeros(n, bool)
    goal = ref.copy()
    for v, q in target.items():
        fixed[v] = True
        goal[v] = q
    used = np.zeros(n, bool)
    used[tris.ravel()] = True
    fixed |= ~used
    a, b, c = tris.T
    E = np.stack([ref[b] - ref[a], ref[c] - ref[a]], 2)   # columns: the two edges per triangle
    area = 0.5 * np.abs(E[:, 0, 0] * E[:, 1, 1] - E[:, 0, 1] * E[:, 1, 0])
    Dinv = np.linalg.inv(E)
    G = np.zeros((T, 3, 2))
    G[:, 1], G[:, 2] = Dinv[:, 0], Dinv[:, 1]
    G[:, 0] = -Dinv[:, 0] - Dinv[:, 1]
    rows, cols = np.repeat(np.arange(T), 3), tris.ravel()
    Dx = sparse.csr_matrix((G[:, :, 0].ravel(), (rows, cols)), shape=(T, n))
    Dy = sparse.csr_matrix((G[:, :, 1].ravel(), (rows, cols)), shape=(T, n))

    def jac(X):
        u, v = X[:, 0], X[:, 1]
        return np.stack([np.stack([Dx @ u, Dy @ u], 1), np.stack([Dx @ v, Dy @ v], 1)], 1)

    def energy(X):
        s1, s2, _, _ = svd2(jac(X))
        s1, s2 = np.maximum(s1, 1e-12), np.maximum(s2, 1e-12)
        return float((area * (s1 ** 2 + s1 ** -2 + s2 ** 2 + s2 ** -2)).sum() / area.sum())

    # the SLIM system, assembled from the triangles; the pins are rows of the identity, so the pattern never changes
    # and CHOLMOD (scikit-sparse, where installed) analyses it once and refactorises only the numbers; scipy's
    # SuperLU otherwise
    K = np.einsum("tkd,tld->tkl", G, G).reshape(T, 9)
    rr = np.broadcast_to(tris[:, :, None], (T, 3, 3)).ravel()
    cc = np.broadcast_to(tris[:, None, :], (T, 3, 3)).ravel()
    dg = np.arange(2 * n)
    R2 = np.concatenate([rr, rr, rr + n, rr + n, dg])
    C2 = np.concatenate([cc, cc + n, cc, cc + n, dg])
    uk, slot = np.unique(C2.astype(np.int64) * (2 * n) + R2, return_inverse=True)
    rows_, cols_ = uk % (2 * n), uk // (2 * n)
    indptr = np.r_[0, np.cumsum(np.bincount(cols_, minlength=2 * n))]
    diag_slot = np.full(2 * n, -1)
    dmask = rows_ == cols_
    diag_slot[rows_[dmask]] = np.flatnonzero(dmask)
    DxT, DyT = Dx.T.tocsr(), Dy.T.tocsr()
    try:
        from sksparse.cholmod import cho_factor
    except ImportError:
        cho_factor = None
    fac, fallbacks, its = [None], [0], [0]

    def slim(X, pins):
        J = jac(X)
        s1, s2, phi, rho = svd2(J)
        S = np.maximum(np.c_[s1, s2], 1e-8)
        w = np.sqrt((S + 1) * (S ** 2 + 1) / S ** 3)
        cp, sp = np.cos(phi), np.sin(phi)
        U = np.stack([np.stack([cp, -sp], 1), np.stack([sp, cp], 1)], 1)
        Rm = np.stack([np.stack([np.cos(rho), -np.sin(rho)], 1), np.stack([np.sin(rho), np.cos(rho)], 1)], 1)
        W = np.einsum("tij,tj,tkj->tik", U, w, U)
        Q = W @ W
        P = Q @ Rm
        vals = np.concatenate([((area * Q[:, i, j])[:, None] * K).ravel() for i, j in ((0, 0), (0, 1), (1, 0), (1, 1))]
                              + [np.zeros(2 * n)])
        data = np.bincount(slot, weights=vals, minlength=len(uk))
        rhs = np.r_[DxT @ (area * P[:, 0, 0]) + DyT @ (area * P[:, 0, 1]),
                    DxT @ (area * P[:, 1, 0]) + DyT @ (area * P[:, 1, 1])]
        fx2 = np.r_[fixed, fixed]
        x0 = np.zeros(2 * n)
        Pn = X.copy()
        Pn[fixed] = pins
        x0[fx2] = np.r_[Pn[fixed, 0], Pn[fixed, 1]]
        r = rhs - sparse.csc_array((data, rows_, indptr), shape=(2 * n, 2 * n)) @ x0
        r[fx2] = x0[fx2]
        data[fx2[rows_] | fx2[cols_]] = 0.0
        data[diag_slot[fx2]] = 1.0
        M = sparse.csc_array((data, rows_, indptr), shape=(2 * n, 2 * n))
        sol = None
        if cho_factor is not None:
            try:
                if fac[0] is None:
                    fac[0] = cho_factor(M, lower=True)
                else:
                    fac[0].factorize(M)
                sol = fac[0].solve(r)
            except Exception:   # near-flat triangles: not positive definite in floating point
                fac[0] = None
                fallbacks[0] += 1
        if sol is None:
            sol = spsolve(M, r)
        Y = X.copy()
        Y[:, 0], Y[:, 1] = sol[:n], sol[n:]
        return Y

    # the release valve: the pinned corners of the triangles that block a stalled step are let go (never the island's
    # edge or a junction of three regions), and at the end pulled back towards their places
    e = np.sort(np.r_[tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]], 1)
    ue, cnt = np.unique(e, axis=0, return_counts=True)
    keep_pinned = np.zeros(n, bool)
    keep_pinned[ue[cnt == 1].ravel()] = True
    keep_pinned[list(hold)] = True
    pinned = np.zeros(n, bool)
    pinned[list(target)] = True
    allowed = max(1, int(cap * pinned.sum()))
    released = np.zeros(n, bool)
    X, good = ref.copy(), ref.copy()
    u, du, least, halvings = 0.0, 1.0 / steps, 1.0 / (steps * 32), 0
    while u < 1 - 1e-12:
        u1 = min([1.0, u + du] + [c for c in (1 / 3, 2 / 3) if c > u + 1e-9])
        want = (ref + (goal - ref) * u1)[fixed]
        if its[0] > budget:
            raise TooSlow(f"over {budget} iterations at {u:.0%} of the way")
        slow = 0
        for it in range(40):
            its[0] += 1
            Y = slim(X, want)
            Y[fixed] = want
            t = max_step(X, Y - X, tris, sgn)
            e0 = energy(X)
            while t > 1e-6:
                if energy(X + t * (Y - X)) <= e0 or not np.allclose(X[fixed], want):
                    break
                t *= 0.5
            X = X + t * (Y - X)
            if np.allclose(X[fixed], want, atol=1e-9) and it >= iters - 1:
                break
            slow = slow + 1 if t < 0.1 else 0
            if slow >= 6:
                break
        if np.allclose(X[fixed], want, atol=1e-6):
            if int(u1 * 4 + 1e-9) > int(u * 4 + 1e-9) or u1 >= 1:
                say(f"solve {u1:4.0%}: energy {energy(X):.3f}, {its[0]} iterations, steps halved {halvings}, "
                    f"pins let go {released.sum()} of {allowed}")
            u, good = u1, X.copy()
            du = min(grow / steps, du * 2)
            continue
        stuck, X = X.copy(), good.copy()
        Yd = slim(stuck, want)
        Yd[fixed] = want
        td = max_step(stuck, Yd - stuck, tris, sgn, keep=1.0, per=True)
        where = "; ".join(f"({stuck[tris[i]].mean(0)[0]:+.3f}, {stuck[tris[i]].mean(0)[1]:+.3f})"
                          for i in np.argsort(td)[:3])
        if du > least:
            du /= 2
            halvings += 1
            say(f"solve at {u:.1%}: stalled short of {u1:.1%} ({its[0]} iterations); trying a step of {du:.4f}; "
                f"held at {where}")
            continue
        def can_go(v):
            return fixed[v] and pinned[v] and not keep_pinned[v] and not released[v]
        blocking = [i for i in np.argsort(td)[:8] if td[i] < 0.5]
        let = list(dict.fromkeys(v for i in blocking for v in tris[i] if can_go(v)))
        ring = {int(v) for i in blocking for v in tris[i]}
        for _ in range(3):   # the blocking triangles all free: the pins nearest them, a ring of triangles at a time
            if let or not ring:
                break
            near = np.flatnonzero(np.isin(tris, list(ring)).any(1))
            ring = {int(v) for v in tris[near].ravel()}
            let = [v for v in sorted(ring) if can_go(v)]
        if not let or released.sum() + len(let) > allowed:
            raise Fold(f"at {u1:.4f} of the way the pins could not reach their places without a fold, held at "
                       f"{where} ({released.sum()} let go of {allowed} allowed, {halvings} halvings)")
        released[let] = True
        fixed[let] = False
        say(f"solve at {u:.1%}: let go {len(let)} pins ({released.sum()} of {allowed} allowed)")
        du = 1.0 / steps
    e_prev = energy(X)
    want = X[fixed].copy()
    for it in range(polish):   # once the pins are home, relax until the energy stops falling
        Y = slim(X, want)
        Y[fixed] = want
        t = max_step(X, Y - X, tris, sgn)
        while t > 1e-6 and energy(X + t * (Y - X)) > e_prev:
            t *= 0.5
        X = X + t * (Y - X)
        e1 = energy(X)
        if e_prev - e1 < 1e-5 * e_prev:
            break
        e_prev = e1
    if released.any():   # each released pin pulled back towards its place, as far as no triangle turns over
        R_ = np.flatnonzero(released)
        for _ in range(40):
            D = np.zeros_like(X)
            D[R_] = goal[R_] - X[R_]
            X = X + max_step(X, D, tris, sgn) * D
            fixed[R_] = True
            for _ in range(3):
                Y = slim(X, X[fixed])
                Y[fixed] = X[fixed]
                X = X + max_step(X, Y - X, tris, sgn) * (Y - X)
            fixed[R_] = False
            if np.linalg.norm(goal[R_] - X[R_], axis=1).max() < 1e-6:
                break
    return X, {"iterations": its[0], "halvings": halvings, "pins_let_go": int(released.sum()),
               "energy": round(energy(X), 4), "superlu_stood_in": fallbacks[0]}


# ------------------------------------------------------------------------------------------------------------ remap

def triangles(faces: list[list[int]]) -> np.ndarray:
    return np.array([[f[0], f[j], f[j + 1]] for f in faces for j in range(1, len(f) - 1)])


def remap(lay: V.Layout, vm: dict[str, Any], budget: int = BUDGET,
          say: Callable[[str], None] = print) -> tuple[np.ndarray, dict[str, Any]]:
    """The layout moved onto its map: the new UVs (one per vt) and the measures of the move."""
    if not vm.get("complies"):
        raise ValueError("its vector map does not comply with the fixed structure: " + "; ".join(vm["breaches"]))
    xy, faces = lay.xy, lay.faces
    target: dict[int, np.ndarray] = {}
    who: dict[int, str] = {}
    for r in vm["order"]:   # lower regions first: a higher one places the border they share
        if r not in vm["regions"]:
            continue
        nodes = np.array(vm["regions"][r])
        if r in V.CENTRAL:
            if lay.by.get(r):
                t = place_central(xy, V.outer_ids(xy, faces, lay.by[r]), nodes)
                target.update(t)
                who.update(dict.fromkeys(t, r))
        else:
            for side, mirror in (("L", False), ("R", True)):
                if lay.by.get(r + side):
                    t = place_paired(xy, V.outer_ids(xy, faces, lay.by[r + side]), nodes, mirror)
                    target.update(t)
                    who.update(dict.fromkeys(t, r + side))
    se = vm["island"]
    c = np.array([0.0, se["c"]])
    past = [v for v, t in target.items() if V.se_size(t - c, se)[0] > 0.99]
    for v in past:   # pulled in, it would pinch the face against the rim
        del target[v]
    rim = place_rim(xy, V.outer_ids(xy, faces, range(len(faces)))[:-1], se)
    target.update(rim)
    who.update(dict.fromkeys(rim, "rim"))
    moves = {v: float(np.linalg.norm(t - xy[v])) for v, t in target.items()}
    most: dict[str, float] = {}
    for v, m in moves.items():
        k = who[v].rstrip("LR") if who[v] != "rim" else "rim"
        most[k] = max(most.get(k, 0.0), m)
    say("largest moves: " + ", ".join(f"{k} {m:.3f}" for k, m in sorted(most.items())))
    tris = triangles(faces)
    a0 = signed(xy, tris)
    sgn = float(np.sign(a0.sum()))
    a0 = a0 * sgn
    regions_at: dict[int, set] = {}
    for f, r in zip(faces, lay.region):
        for v in f:
            regions_at.setdefault(v, set()).add(r)
    placed = dict(target)
    freed = 0
    for _ in range(5):   # a triangle pinned at all three corners that its places turn over or flatten goes free
        pinned = np.array([all(v in target for v in t) for t in tris])
        T = np.array([target.get(v, xy[v]) for v in range(len(xy))])
        bad = pinned & (signed(T, tris) * sgn <= 0.2 * a0)
        if not bad.any():
            break
        for t in tris[bad]:
            for v in t:
                if target.pop(v, None) is not None:
                    freed += 1
    hold = [v for v, ks in regions_at.items() if len(ks) >= 3 and v in target]
    say(f"pins: {len(target)}; let go at the rim {len(past)}, where a pinned triangle would turn over {freed}")
    new, how = progressive(xy, tris, target, sgn, hold=hold, budget=budget, say=say)
    a = signed(new, tris) * sgn
    ratio = (a / a.sum()) / (a0 / a0.sum())
    off = np.array([np.linalg.norm(new[v] - t) for v, t in placed.items()])
    m = np.array(list(moves.values()))
    stats = {"pins": len(target), "pin_move_median": round(float(np.median(m)), 4),
             "pin_move_most": round(float(m.max()), 4), "largest_moves": {k: round(v, 4) for k, v in most.items()},
             "let_go_at_rim": len(past), "pins_freed": freed, **how,
             "flipped": int((a <= 0).sum()), "squeeze_p0.1": round(float(np.percentile(ratio, 0.1)), 3),
             "stretch_p99.9": round(float(np.percentile(ratio, 99.9)), 2),
             "off_map_p99": round(float(np.percentile(off, 99)), 4), "off_map_most": round(float(off.max()), 4)}
    return 0.5 + new / (2 * EXT) * (1 - 2 * MARGIN), stats


def resample(old_uv: np.ndarray, new_uv: np.ndarray, tris: np.ndarray, src, size: int = 2048, margin: int = 16):
    """The colour on the new layout: each texel's triangle in the new UVs, its barycentric place, the old UVs there;
    the island grown by `margin` pixels. Returns the image and the mask of texels the island covers."""
    from PIL import Image, ImageDraw
    idx = Image.new("I", (size, size), -1)
    d = ImageDraw.Draw(idx)
    P = np.c_[new_uv[:, 0] * size, (1 - new_uv[:, 1]) * size]
    for t, (a, b, c) in enumerate(tris):
        d.polygon([tuple(P[a]), tuple(P[b]), tuple(P[c])], fill=t)
    idx = np.asarray(idx)
    rows, cols = np.nonzero(idx >= 0)
    t = idx[rows, cols]
    q = np.c_[cols + 0.5, rows + 0.5]
    A, B, C = P[tris[t, 0]], P[tris[t, 1]], P[tris[t, 2]]
    v0, v1, v2 = B - A, C - A, q - A
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    den = np.where(np.abs(den) < 1e-12, 1e-12, den)
    l1 = np.clip((v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den, 0, 1)
    l2 = np.clip((v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den, 0, 1)
    s = np.maximum(l1 + l2, 1)
    l1, l2 = l1 / s, l2 / s
    o = (1 - l1 - l2)[:, None] * old_uv[tris[t, 0]] + l1[:, None] * old_uv[tris[t, 1]] + l2[:, None] * old_uv[tris[t, 2]]
    S = np.asarray(src.convert("RGB"), float)
    H, W = S.shape[:2]
    out = np.zeros((size, size, 3))
    for ch in range(3):
        out[rows, cols, ch] = ndimage.map_coordinates(S[..., ch], [(1 - o[:, 1]) * H - 0.5, o[:, 0] * W - 0.5],
                                                      order=1, mode="nearest")
    inside = idx >= 0
    dist, (ir, ic) = ndimage.distance_transform_edt(~inside, return_indices=True)
    grow = (~inside) & (dist <= margin)
    out[grow] = out[ir[grow], ic[grow]]
    return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8)), inside


def with_uvs(obj_text: str, uv: np.ndarray) -> str:
    """The OBJ with its vt lines replaced, in order, by the new UVs; nothing else changes."""
    lines = obj_text.splitlines()
    k = sum(ln.startswith("vt ") for ln in lines)
    if k != len(uv):
        raise ValueError(f"the OBJ has {k} UVs but the layout {len(uv)}")
    out, k = [], 0
    for ln in lines:
        if ln.startswith("vt "):
            ln = f"vt {uv[k, 0]:.6f} {uv[k, 1]:.6f}"
            k += 1
        out.append(ln)
    if k != len(uv):
        raise ValueError(f"the OBJ has {k} UVs but the layout {len(uv)}")
    return "\n".join(out) + "\n"


def clock() -> Callable[[str], None]:
    """A progress printer: each line with the seconds since it was made."""
    t0 = time.time()
    return lambda msg: print(f"[{time.time() - t0:6.1f} s] {msg}", flush=True)
