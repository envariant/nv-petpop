"""Straighten the borders of a quad mesh's face regions so they run along edge loops (head_face_regions.py).

A border drawn face by face across a quad mesh is a staircase: it turns at every other vertex. Here each region's
outline is replaced by the path along the mesh's edges that turns least, near where the outline was:

    turn        at a vertex of valence n, a path that leaves k faces on one side turns |n/2 - k| quarter turns (less
                1/2 at an odd pole): straight on along an edge loop is 0, a corner 1, one step (two corners) 2
    cost        each edge's length (over the mean edge) + turn_weight per quarter turn + band_weight * d^2 per edge,
                d its distance in rings from the outline it replaces; only within `band` rings of that outline

The regions are straightened one at a time, in the order given, and each is then fixed: a later region's border may
run along a fixed region's border but never through one. A region is fitted together with the fixed regions it
touches, so the brows' outline is the band above the eye with the eye's lower edge, which the eye's outline already
fixed. The mesh is one half of a mirrored head (its open border the midline): an outline that reaches the midline is a
path from it back to it, which leaves and meets it square, so the mirrored halves join without a kink; one that does
not is a closed path, found as the cheapest path once round (it crosses a cut from inside the outline to beyond the
band an odd number of times), twice: from a point of the outline, then from the far side of the first answer. Faces
whose side changed take the region, or, leaving it, the region beside them.

Numpy and heapq only: it runs in Blender's Python.
"""
from __future__ import annotations

import bisect
import heapq
from collections import Counter, deque

import numpy as np

DEFAULTS = {
    # tried in turn until an outline has at most one step more than its poles force (see excess); failing that, the
    # one that came closest
    "stages": [{"turn_weight": 6.0, "band": 4, "band_weight": 0.25, "gate_every": 12},
               {"turn_weight": 20.0, "band": 6, "band_weight": 0.05, "gate_every": 24},
               {"turn_weight": 60.0, "band": 8, "band_weight": 0.02, "gate_every": 48}],
    "max_excess": 2.0,   # quarter turns: one step
    "max_states": 300_000,   # a search that grows past this many states gives up: the outline stays as drawn
    "max_loss": 0.6,     # an outline whose straightening would take more than this share of its region stays as drawn
                         # (or {region: share}: the guard for those regions only)
}


class TooBig(Exception):
    """A path search grew past max_states."""


def _edge(a: int, b: int) -> tuple[int, int]:
    return (a, b) if a < b else (b, a)


class Quads:
    """A polygon mesh's vertices (renumbered 0..nv-1), edges, face adjacency and each vertex's ring: its neighbours
    in order round it, ring_faces[v][i] lying between ring[v][i] and ring[v][i + 1]. A vertex on the open border has
    an open ring (one more neighbour than faces)."""

    def __init__(self, co: np.ndarray, fv: list[np.ndarray]):
        used = np.unique(np.concatenate([np.asarray(f) for f in fv]))
        local = {int(g): i for i, g in enumerate(used)}
        self.co = np.asarray(co, float)[used]
        self.fv = [[local[int(g)] for g in f] for f in fv]
        self.nv, self.nf = len(used), len(fv)
        succ: list[dict[int, tuple[int, int]]] = [dict() for _ in range(self.nv)]
        self.edge_faces: dict[tuple[int, int], list[int]] = {}
        for f, p in enumerate(self.fv):
            n = len(p)
            for i, v in enumerate(p):
                nxt, prv = p[(i + 1) % n], p[i - 1]
                succ[v][nxt] = (prv, f)   # round v: from the edge to nxt, across f, to the edge to prv
                self.edge_faces.setdefault(_edge(v, nxt), []).append(f)
        self.ring: list[list[int]] = []
        self.ring_faces: list[list[int]] = []
        self.border = np.zeros(self.nv, bool)
        self.odd = np.zeros(self.nv, bool)   # not one fan of faces (non-manifold, or faces wound against each other)
        for v in range(self.nv):
            s = succ[v]
            preds = {r for r, _ in s.values()}
            starts = [w for w in s if w not in preds]
            first = starts[0] if starts else min(s)
            ring, faces, w = [first], [], first
            while w in s and len(faces) < len(s):   # never more steps than the vertex has faces
                r, f = s[w]
                faces.append(f)
                if r == first:
                    break
                ring.append(r)
                w = r
            self.odd[v] = len(starts) > 1 or len(faces) != len(s) or len(set(ring)) != len(ring)
            self.border[v] = bool(starts) and not self.odd[v]
            self.ring.append(ring)
            self.ring_faces.append(faces)
        self.pos = [{w: i for i, w in enumerate(r)} for r in self.ring]
        self.mean_edge = float(np.mean([np.linalg.norm(self.co[a] - self.co[b]) for a, b in self.edge_faces]))
        self.fadj: list[list[tuple[int, tuple[int, int]]]] = [[] for _ in range(self.nf)]
        for e, fs in self.edge_faces.items():
            if len(fs) == 2:
                self.fadj[fs[0]].append((fs[1], e))
                self.fadj[fs[1]].append((fs[0], e))

    def turn(self, v: int, u: int, w: int) -> float:
        """Quarter turns of a path u -> v -> w through an inner vertex v."""
        n = len(self.ring_faces[v])
        k = (self.pos[v][w] - self.pos[v][u]) % n
        return abs(n / 2 - k) - (n % 2) / 2

    def signed_turn(self, v: int, u: int, w: int) -> float:
        """Quarter turns of u -> v -> w, positive to the left (fewer faces on the left)."""
        n = len(self.ring_faces[v])
        return n / 2 - (self.pos[v][w] - self.pos[v][u]) % n

    def end_turn(self, v: int, u: int) -> float:
        """Quarter turns off square of a path between border vertex v and its neighbour u."""
        n = len(self.ring_faces[v])
        return abs(n / 2 - self.pos[v][u]) - (n % 2) / 2


def outline_paths(q: Quads, inside: np.ndarray) -> list[tuple[list[int], bool]]:
    """The outline of a set of faces as vertex paths with the set on the left: (path, closed). An open path runs from
    the border to the border. Where the set touches itself only at a vertex, the outline passes through it."""
    halves = []
    for f in np.flatnonzero(inside):
        p = q.fv[f]
        for i, a in enumerate(p):
            b = p[(i + 1) % len(p)]
            fs = q.edge_faces[_edge(a, b)]
            if len(fs) == 2 and not inside[fs[0] if fs[1] == f else fs[1]]:
                halves.append((a, b))
    nxt: dict[tuple[int, int], tuple[int, int]] = {}
    for a, b in halves:
        ring, faces, n = q.ring[b], q.ring_faces[b], len(q.ring_faces[b])
        if q.odd[b] or a not in q.pos[b]:
            continue   # the outline stops at a vertex that is not one fan of faces
        j = q.pos[b][a]
        for _ in range(len(ring) + 1):   # round b, back from a through the set's faces, to an outside face behind
            j -= 1
            if j < 0:
                if q.border[b]:
                    break       # the set reaches the border here: the path ends at b
                j += len(ring)
            behind = faces[j - 1] if j >= 1 else (None if q.border[b] else faces[n - 1])
            if behind is None:
                break
            if not inside[behind]:
                nxt[(a, b)] = (b, ring[j])
                break
    pred = set(nxt.values())
    seen: set[tuple[int, int]] = set()
    paths = []
    for h in halves:
        if h in pred:
            continue
        path = [h[0], h[1]]
        seen.add(h)
        while h in nxt and nxt[h] not in seen:   # never round a loop it ran into
            h = nxt[h]
            seen.add(h)
            path.append(h[1])
        paths.append((path, False))
    for h in halves:
        if h in seen:
            continue
        path, start = [h[0]], h
        while h is not None and h not in seen:
            seen.add(h)
            path.append(h[1])
            h = nxt.get(h)
        if h == start:
            paths.append((path[:-1], True))
        else:   # it ran into another path, or stopped at an odd vertex: not a loop (straighten leaves it)
            paths.append((path, False))
    return paths


def rings(q: Quads, seeds, limit: int) -> np.ndarray:
    """Each vertex's distance in edges from the seeds, up to limit (limit + 1 beyond)."""
    d = np.full(q.nv, limit + 1)
    seeds = [int(s) for s in seeds]
    d[seeds] = 0
    dq = deque(seeds)
    while dq:
        v = dq.popleft()
        if d[v] >= limit:
            continue
        for w in q.ring[v]:
            if d[w] > d[v] + 1:
                d[w] = d[v] + 1
                dq.append(w)
    return d


def flood(q: Quads, start: int, walls: set) -> np.ndarray:
    """The faces reachable from start without crossing an edge in walls."""
    out = np.zeros(q.nf, bool)
    out[start] = True
    dq = deque([start])
    while dq:
        f = dq.popleft()
        for g, e in q.fadj[f]:
            if not out[g] and e not in walls:
                out[g] = True
                dq.append(g)
    return out


def path_edges(path: list[int], closed: bool) -> set:
    e = {_edge(a, b) for a, b in zip(path, path[1:])}
    if closed:
        e.add(_edge(path[-1], path[0]))
    return e


def turns(q: Quads, path: list[int], closed: bool) -> float:
    """The quarter turns along a path, its ends' squareness to the border included."""
    t = sum(q.turn(v, u, w) for u, v, w in zip(path, path[1:], path[2:]))
    if closed:
        t += q.turn(path[0], path[-1], path[1]) + q.turn(path[-1], path[-2], path[0])
    else:
        t += q.end_turn(path[0], path[1]) + q.end_turn(path[-1], path[-2])
    return float(t)


def excess(q: Quads, path: list[int], closed: bool) -> float:
    """Quarter turns beyond those the path's course needs: the turns one way and the other, less the net turn (which
    for a closed path the poles inside it fix), and an open path's ends off square. A path that keeps to edge loops
    has 0; one step (a turn and a turn back) is 2."""
    p = path + path[:2] if closed else path
    t = [q.signed_turn(v, u, w) for u, v, w in zip(p, p[1:], p[2:])]
    e = sum(abs(x) for x in t) - abs(sum(t))
    if not closed:
        e += q.end_turn(path[0], path[1]) + q.end_turn(path[-1], path[-2])
    return float(e)


def _cheapest(q: Quads, sources, step, gates: list[set], finish, tw: float, near, max_states: int) -> list[int] | None:
    """Dijkstra over states (came from u, at v, gates passed). sources: (cost, u, v); step(v, w): edge cost or None;
    gates: vertex sets to be visited in order; finish(u, v): the cost of ending there, or None (only once every gate
    is passed); near(v, g): whether a path at v may have passed g gates (it keeps the states to those near where v
    lies along the outline, so they grow with the outline's length, not its square). Returns the vertex path, first u
    to last v. Raises TooBig past max_states states."""
    best: dict = {}
    back: dict = {}
    heap = []
    n = len(gates)
    for c, u, v in sources:
        s = (u, v, int(n > 0 and v in gates[0]))
        if c < best.get(s, np.inf):
            best[s], back[s] = c, None
            heap.append((c, 0, s))
    heapq.heapify(heap)
    while heap:
        c, final, s = heapq.heappop(heap)
        if final:
            out, t = [], s
            while t is not None:
                out.append(t[1])
                first = t
                t = back[t]
            return [first[0]] + out[::-1]
        if c > best.get(s, np.inf):
            continue
        u, v, g = s
        if g == n:
            x = finish(u, v)
            if x is not None:
                heapq.heappush(heap, (c + x, 1, s))
        if q.border[v]:
            continue
        for w in q.ring[v]:
            if w == u:
                continue
            e = step(v, w)
            if e is None:
                continue
            t = (v, w, g + 1 if g < n and w in gates[g] else g)
            if not near(w, t[2]):
                continue
            nc = c + e + tw * q.turn(v, u, w)
            if nc < best.get(t, np.inf):
                best[t], back[t] = nc, s
                heapq.heappush(heap, (nc, 0, t))
                if len(best) > max_states:
                    raise TooBig(f"the path search passed {max_states} states")
    return None


def _gate(q: Quads, path: list[int], i: int, d: np.ndarray, band: int) -> set:
    """A line across the band at path[i]: path[i] and the straightest walks from it away from the path on both sides,
    each as far as the band, or until the distance stops growing (the middle of a thin region), or to a vertex that
    is not one fan of faces, where no turn can be counted."""
    p = path[i]
    gate = {p}
    for w0 in q.ring[p]:
        if d[w0] != 1:
            continue
        prev, cur = p, w0
        gate.add(cur)
        while d[cur] < band and not q.border[cur] and not q.odd[cur]:
            ahead = [w for w in q.ring[cur] if d[w] == d[cur] + 1]
            if not ahead:
                break
            nxt = min(ahead, key=lambda w: q.turn(cur, prev, w))
            prev, cur = cur, nxt
            gate.add(cur)
    return gate


def _along(q: Quads, path: list[int], d: np.ndarray, band: int) -> np.ndarray:
    """For each vertex within the band, the index in path of the path vertex nearest it (in rings); -1 beyond."""
    at = np.full(q.nv, -1)
    seen = np.zeros(q.nv, bool)
    dq = deque()
    for i, v in enumerate(path):
        if not seen[v]:
            seen[v], at[v] = True, i
            dq.append(v)
    while dq:
        v = dq.popleft()
        for w in q.ring[v]:
            if not seen[w] and d[w] <= band:
                seen[w], at[w] = True, at[v]
                dq.append(w)
    return at


def fit(q: Quads, path: list[int], closed: bool, blocked: set, hug: set, params: dict):
    """The cheapest path to replace an outline path (see the module docstring), or None. blocked: edges it may not
    use; hug: edges along a fixed region, which cost only their turns, so a path keeps to them. The path passes the
    gates (lines across the band, every `gate_every` edges of the old path) in order, so it can neither shrink to a
    small loop nor cut across a thin region."""
    band, tw, bw = params["band"], params["turn_weight"], params["band_weight"]
    d = rings(q, path, band)
    memo: dict = {}

    def step(v: int, w: int):
        key = _edge(v, w)
        if key not in memo:
            ok = d[w] <= band and key not in blocked and not (q.border[v] and q.border[w]) and not q.odd[w]
            memo[key] = None if not ok else 0.0 if key in hug else (
                float(np.linalg.norm(q.co[v] - q.co[w])) / q.mean_edge + bw * (0.5 * (d[v] + d[w])) ** 2)
        return memo[key]

    n = len(path)
    k = max(3, n // params["gate_every"])
    marks = [round(i * n / k) for i in range(k)]
    along = _along(q, path, d, band)   # each band vertex's nearest place on the old path
    cap = params["max_states"]

    if not closed:
        gates = [_gate(q, path, m, d, band) for m in marks[1:]]

        def near(v: int, g: int) -> bool:
            return abs(g - bisect.bisect_right(marks[1:], along[v])) <= 1
        da, db = rings(q, [path[0]], 2 * band), rings(q, [path[-1]], 2 * band)
        ends_a = [int(v) for v in np.flatnonzero(q.border & (d <= band)) if da[v] < db[v]]
        ends_b = {int(v) for v in np.flatnonzero(q.border & (d <= band)) if db[v] < da[v]}
        sources = []
        for s in ends_a:
            for w in q.ring[s]:
                e = None if q.border[w] else step(s, w)
                if e is not None:
                    sources.append((e + tw * q.end_turn(s, w), s, w))
        return _cheapest(q, sources, lambda v, w: step(v, w) if not q.border[w] or w in ends_b else None, gates,
                         lambda u, v: tw * q.end_turn(v, u) if v in ends_b else None, tw, near, cap)

    all_gates = [_gate(q, path, m, d, band) for m in marks]

    def closed_from(s: int, w0: int, after: int):
        """From s along s -> w0, through the gates after gate `after` in turn, back to s."""
        e = step(s, w0)
        if e is None:
            return None
        gates = all_gates[after + 1:] + all_gates[:after]
        rel = sorted((m - marks[after]) % n for m in marks[after + 1:] + marks[:after])

        def near(v: int, g: int) -> bool:   # counted round the loop from the start, so k gates is also 0
            off = abs(g - bisect.bisect_right(rel, (along[v] - marks[after]) % n))
            return min(off, k - off) <= 1
        found = _cheapest(q, [(e, s, w0)], step, gates, lambda u, v: tw * q.turn(s, u, w0) if v == s else None, tw,
                          near, cap)
        return found[:-1] if found else None   # it ends where it began

    first = closed_from(path[0], path[1], 0)
    if first is None:
        return None
    # again from the first answer where it passes the gate half way round, so the start is no longer forced
    half = k // 2
    at = next((i for i, v in enumerate(first) if v in all_gates[half]), None)
    if at is None:
        return first
    second = closed_from(first[at], first[(at + 1) % len(first)], half)
    return second or first


def straighten(q: Quads, lab: np.ndarray, order, params: dict | None = None):
    """lab (one region per face of q) with the outlines of the regions in order straightened, and per region the
    quarter turns of each outline path before and after, and any outline left as it was, with why."""
    p = {**DEFAULTS, **(params or {})}
    lab = lab.copy()
    fixed = np.zeros(q.nf, bool)
    report = {}
    for k in order:
        mine = lab == k
        if not mine.any():
            continue
        blocked = {e for e, fs in q.edge_faces.items() if len(fs) == 2 and fixed[fs[0]] and fixed[fs[1]]}
        hug = {e for e, fs in q.edge_faces.items() if len(fs) == 2 and fixed[fs[0]] != fixed[fs[1]]}
        before, after, skipped = [], [], []
        paths = outline_paths(q, mine)
        current = [path_edges(path, closed) for path, closed in paths]
        for i, (path, closed) in enumerate(paths):
            hops = list(zip(path, path[1:] + ([path[0]] if closed else [])))
            if len(path) < 4 or all(fixed[_right_face(q, a, b)] for a, b in hops):
                continue   # too short, or all along fixed regions, so already straight
            what = f"{'closed' if closed else 'open'} outline of {len(path)} edges"
            if q.odd[path].any() or not (closed or (q.border[path[0]] and q.border[path[-1]])):
                skipped.append(f"{what}: it meets a vertex that is not one fan of faces")
                continue
            new, least = None, np.inf
            too_big = None
            for stage in p["stages"]:   # the first with at most one step, else the one with fewest extra turns
                try:
                    tried = fit(q, path, closed, blocked, hug, {**stage, "max_states": p["max_states"]})
                except TooBig as exc:
                    too_big = str(exc)
                    break   # a wider stage would only search more
                if tried is not None and len(tried) >= 3 and excess(q, tried, closed) < least:
                    new, least = tried, excess(q, tried, closed)
                    if least <= p["max_excess"]:
                        break
            if new is None:
                skipped.append(f"{what}: {too_big or 'no path in the band'}")
                continue
            # the region's outlines, this one replaced, cut the faces into pieces; a piece is the region's when most
            # of it was (one outline alone need not part the faces: an ear fused to the cheek makes a handle)
            walls = set().union(*(e for j, e in enumerate(current) if j != i), path_edges(new, closed))
            region = _pieces_of(q, walls, mine)
            changed = region != mine
            if changed.sum() > 4 * p["stages"][-1]["band"] * len(path) + 50:
                skipped.append(f"{what}: {int(changed.sum())} faces would change side")
                continue
            lost = int((mine & ~region).sum())
            limit = p["max_loss"].get(k, 1.0) if isinstance(p["max_loss"], dict) else p["max_loss"]
            if lost > limit * mine.sum():   # its outlines no longer part it from what is around it
                skipped.append(f"{what}: the region would lose {lost} of its {int(mine.sum())} faces")
                continue
            before.append(excess(q, path, closed))
            after.append(excess(q, new, closed))
            current[i] = path_edges(new, closed)
            lab[region & ~mine & ~fixed] = k
            _hand_over(q, lab, np.flatnonzero(mine & ~region & ~fixed), k, fixed)
            mine = lab == k
        report[k] = {"before": before, "after": after, "skipped": skipped}
        fixed |= lab == k
    return lab, report


def _left_face(q: Quads, a: int, b: int):
    """The face with a -> b in its winding (on the left of a -> b)."""
    for f in q.edge_faces[_edge(a, b)]:
        p = q.fv[f]
        i = p.index(a)
        if p[(i + 1) % len(p)] == b:
            return f
    return None


def _right_face(q: Quads, a: int, b: int):
    return _left_face(q, b, a)


def _pieces_of(q: Quads, walls: set, mine: np.ndarray) -> np.ndarray:
    """The faces of the pieces (parted by walls) most of whose faces are in mine."""
    piece = np.full(q.nf, -1)
    out = np.zeros(q.nf, bool)
    for s in range(q.nf):
        if piece[s] >= 0:
            continue
        piece[s] = s
        members, dq = [s], deque([s])
        while dq:
            f = dq.popleft()
            for g, e in q.fadj[f]:
                if piece[g] < 0 and e not in walls:
                    piece[g] = s
                    members.append(g)
                    dq.append(g)
        if 2 * int(mine[members].sum()) > len(members):
            out[members] = True
    return out


def _hand_over(q: Quads, lab: np.ndarray, faces: np.ndarray, k: int, fixed: np.ndarray) -> None:
    """Faces leaving region k take the commonest other region beside them that is not fixed, working inwards; one
    with only fixed regions and k beside it stays in k (a fixed region never grows)."""
    todo = set(int(f) for f in faces)
    lab[list(todo)] = -1
    while todo:
        done = {}
        for f in todo:
            around = [lab[g] for g, _ in q.fadj[f] if lab[g] >= 0 and lab[g] != k and not fixed[g]]
            if around:
                done[f] = Counter(around).most_common(1)[0][0]
        if not done:
            for f in todo:
                lab[f] = k
            return
        for f, v in done.items():
            lab[f] = v
        todo -= set(done)
