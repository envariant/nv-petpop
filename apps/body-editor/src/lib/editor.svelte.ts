/** Everything the editor knows, as runes: who is signed in, the breeds, their versions, and the shape on the stage.
 * Every edit goes through a method here, which saves the breed's draft 600 ms after the last change. */
import * as BS from '@petpop/body-shape';
import type { Built, Group, Shape } from '@petpop/body-shape';
import { api, SignedOut } from './api';
import { canon, shapeKey } from './canon';
import type { Breed, BreedData, Entry, Filter, Reference, Verdict, Version } from './types';

type Leg = 'fore' | 'hind';
/** How much each leg's upper joint bends when "Fit to the ground" stretches it. */
const FIT_BEND: Record<Leg, number> = { fore: 0.97, hind: 0.88 };
const SLIDERS = 'body-editor-sliders';
const PARAMS_OPEN = 'body-editor-params-open';
const CARD_SIDE = 'body-editor-card-side';
const REF_CHOICE = 'body-editor-reference';
const SHAPE_OPACITY = 'body-editor-shape-opacity';
const REFS_PANEL = 'body-editor-references-open';
/** which handle sets each parameter, "group.key" to handle id */
export const HANDLE_OF: Record<string, string> = {
  ...Object.fromEntries(BS.HANDLES.flatMap((h) => h.params.map(([g, k]) => [`${g}.${k}`, h.id]))),
  'size.height': 'scale-height',
  'tail.kind': 'tail-kind',
};
/** the height scale's handles: the withers (the height), the brisket and the loin (where the body meets the legs) */
export type ScaleHandle = 'scale-height' | 'scale-brisket' | 'scale-loin';

export class Editor {
  me = $state<string | null>(null);
  /** null until the first answer from /api/me */
  signedIn = $state<boolean | null>(null);
  loginError = $state('');
  data = $state.raw<BreedData | null>(null);
  entries = $state.raw<Record<string, Entry>>({});
  cur = $state<string | null>(null);
  shape = $state<Shape | null>(null);
  notes = $state('');
  filter = $state<Filter>('all');
  query = $state('');
  busy = $state(false);
  /** a message under the review buttons: a draft or version the server refused */
  message = $state('');
  show = $state({ joints: true, start: false, ghosts: false, refs: false });
  /** each breed's reference photographs, once asked for (undefined: not yet; null: the server has no library) */
  refs = $state.raw<Record<string, Reference[] | null>>({});
  /** the reference laid under each breed, by its id: remembered between visits */
  refChoice = $state<Record<string, string>>(JSON.parse(localStorage.getItem(REF_CHOICE) ?? '{}'));
  /** how solid the drawn dog is over a reference: 1 hides the photograph under it, 0 shows only the photograph */
  /** the reference panel open, or folded to its title while the photograph stays under the drawing: remembered */
  refsPanel = $state(localStorage.getItem(REFS_PANEL) !== '0');
  shapeOpacity = $state(Math.min(1, Math.max(0, +(localStorage.getItem(SHAPE_OPACITY) ?? 0.6))));
  /** the handle under the pointer, on the drawing or in the parameters: both light it up */
  hot = $state<string | null>(null);
  /** the sections whose drag-set parameters show their sliders too (by default only the drawing sets them) */
  sliders = $state<Record<string, boolean>>(JSON.parse(localStorage.getItem(SLIDERS) ?? '{}'));
  /** the overlays on the drawing: the parameters on its right (remembered), a breed's versions on its left */
  showParams = $state(localStorage.getItem(PARAMS_OPEN) === '1');
  showVersions = $state(false);
  /** the card's width on screen: once it opens, the drawing keeps clear of it */
  cardW = $state(320);
  /** which side the card is snapped to: the drawing keeps clear of it there */
  cardSide = $state<'left' | 'right'>(localStorage.getItem(CARD_SIDE) === 'left' ? 'left' : 'right');
  cardH = $state(0);
  /** bumped when the view should be framed afresh: another breed, a version shown, the starting shape */
  reframe = $state(0);
  /** the drawing is zoomed or panned away from the whole dog; fit() brings the whole dog back */
  zoomed = $state(false);
  fitCount = $state(0);
  fit(): void {
    this.fitCount++;
  }

  byId = $derived(Object.fromEntries((this.data?.breeds ?? []).map((b) => [b.id, b])) as Record<string, Breed>);
  order = $derived((this.data?.breeds ?? []).map((b) => b.id));
  breed = $derived(this.cur ? this.byId[this.cur] : null);
  /** the height at the withers in cm: everything drawn in H is drawn this many cm to the H */
  k = $derived(this.shape?.size?.height ?? this.breed?.height_cm ?? 1);
  built = $derived<Built | null>(this.shape && this.breed ? BS.build(this.shape, this.breed.ctx) : null);
  /** the version whose shape is on the stage, if any: the review buttons wait until the shape is new */
  here = $derived(this.cur && this.shape ? this.versionOf(this.cur, this.shape) : null);
  /** how many values differ from the latest version, or from the starting shape before there is one */
  changes = $derived.by(() => {
    if (!this.cur || !this.shape) return 0;
    const a = canon(this.shape) as Record<string, unknown>;
    const b = canon(this.latest(this.cur)?.shape ?? this.start(this.cur)) as Record<string, unknown>;
    let n = 0;
    for (const g of new Set([...Object.keys(a), ...Object.keys(b)])) {
      const x = a[g], y = b[g];
      if (x && y && typeof x === 'object' && typeof y === 'object') {
        const xs = x as Record<string, unknown>, ys = y as Record<string, unknown>;
        for (const k of new Set([...Object.keys(xs), ...Object.keys(ys)])) if (JSON.stringify(xs[k]) !== JSON.stringify(ys[k])) n++;
      } else if (JSON.stringify(x) !== JSON.stringify(y)) n++;
    }
    return n;
  });
  atStart = $derived(!!(this.cur && this.shape && shapeKey(this.shape) === shapeKey(this.start(this.cur))));

  #starts: Record<string, Shape> = {};
  #timer: ReturnType<typeof setTimeout> | null = null;
  #pending: (() => Promise<void>) | null = null;

  // ---------------------------------------------------------------- versions
  start(id: string): Shape {
    const b = this.byId[id];
    return (this.#starts[id] ??= BS.defaults(b.fit, b.ctx));
  }
  versions(id: string): Version[] {
    return this.entries[id]?.versions ?? [];
  }
  latest(id: string): Version | null {
    const v = this.versions(id);
    return v.length ? v[v.length - 1] : null;
  }
  /** the newest version with this shape: its verdict is the shape's standing one */
  versionOf(id: string, shape: Shape): Version | null {
    const k = shapeKey(shape);
    return [...this.versions(id)].reverse().find((v) => shapeKey(v.shape) === k) ?? null;
  }
  /** a verdict can be recorded for a new shape, or for a known one to change its standing verdict, without edits */
  canRecord(verdict: Verdict): boolean {
    return !!this.cur && !!this.shape && !this.busy && this.here?.verdict !== verdict;
  }
  verdict(id: string): Verdict | '' {
    return this.latest(id)?.verdict ?? '';
  }
  /** what the list marks a breed with: unsaved edits, or its latest verdict */
  status(id: string): Verdict | 'draft' | '' {
    return this.entries[id]?.draft ? 'draft' : this.verdict(id);
  }

  // ---------------------------------------------------------------- signing in
  async boot(): Promise<void> {
    const res = await fetch('/api/me');
    if (!res.ok) {
      this.signedIn = false;
      return;
    }
    this.me = (await res.json()).user;
    await this.load();
  }
  async login(name: string, password: string): Promise<boolean> {
    const res = await fetch('/api/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, password }),
    });
    if (!res.ok) {
      this.loginError = (await res.text()) || 'Could not sign in.';
      return false;
    }
    this.loginError = '';
    this.me = (await res.json()).user;
    await this.load();
    return true;
  }
  async logout(): Promise<void> {
    await this.flush();
    await fetch('/api/logout', { method: 'POST' });
    this.me = null;
    this.signedIn = false;
  }
  async load(): Promise<void> {
    try {
      this.data ??= await api<BreedData>('GET', '/api/breeds');
      const all = (await api<{ breeds: Record<string, Entry> }>('GET', '/api/versions')).breeds ?? {};
      this.entries = all;
    } catch (err) {
      return this.#fail(err);
    }
    this.signedIn = true;
    void this.loadRefCounts();
    const want = decodeURIComponent(location.hash.slice(1));
    this.open(this.byId[want] ? want : (this.cur ?? this.order[0]));
  }
  #fail(err: unknown): void {
    if (err instanceof SignedOut) {
      this.signedIn = false;
      return;
    }
    this.message = err instanceof Error ? err.message : String(err);
  }

  // ---------------------------------------------------------------- reference photographs
  /** how many reference photographs each breed has; null until known */
  refCounts = $state.raw<Record<string, number> | null>(null);
  async loadRefCounts(): Promise<void> {
    if (this.refCounts) return;
    try {
      this.refCounts = (await api<{ counts: Record<string, number> }>('GET', '/api/references')).counts;
    } catch (err) {
      this.#fail(err);
    }
  }
  /** whether a breed has reference photographs: null while that is not yet known */
  hasRefs(id: string | null): boolean | null {
    if (!id || !this.refCounts) return null;
    return (this.refCounts[id] ?? 0) > 0;
  }
  #asking = new Set<string>();
  /** Ask the server for a breed's references, once. */
  async loadRefs(id: string): Promise<void> {
    if (id in this.refs || this.#asking.has(id)) return;
    this.#asking.add(id);
    try {
      const got = await api<{ references: Reference[]; library: boolean }>('GET', `/api/references/${id}`);
      this.refs = { ...this.refs, [id]: got.library ? got.references : null };
    } catch (err) {
      this.#fail(err);
    } finally {
      this.#asking.delete(id);
    }
  }
  /** the reference under the current breed: the one chosen, else the one its outline was traced from, else the first */
  ref = $derived.by<Reference | null>(() => {
    const list = this.cur ? this.refs[this.cur] : null;
    if (!list?.length) return null;
    return list.find((r) => r.id === this.refChoice[this.cur!]) ?? list.find((r) => r.picked) ?? list[0];
  });
  chooseRef(id: string): void {
    if (!this.cur) return;
    this.refChoice = { ...this.refChoice, [this.cur]: id };
    localStorage.setItem(REF_CHOICE, JSON.stringify(this.refChoice));
  }
  toggleRefsPanel(): void {
    this.refsPanel = !this.refsPanel;
    localStorage.setItem(REFS_PANEL, this.refsPanel ? '1' : '0');
  }
  setShapeOpacity(v: number): void {
    this.shapeOpacity = Math.min(1, Math.max(0, v));
    localStorage.setItem(SHAPE_OPACITY, String(this.shapeOpacity));
  }

  // ---------------------------------------------------------------- moving between breeds
  open(id: string): void {
    void this.flush();
    this.cur = id;
    const e = this.entries[id];
    this.shape = structuredClone(e?.draft?.shape ?? this.latest(id)?.shape ?? this.start(id));
    this.notes = e?.draft?.notes ?? '';
    this.message = '';
    this.reframe++;
    if (location.hash.slice(1) !== id) history.replaceState(null, '', `#${id}`);
  }
  step(d: number): void {
    if (!this.cur) return;
    const i = this.order.indexOf(this.cur);
    this.open(this.order[(i + d + this.order.length) % this.order.length]);
  }
  visible(): Breed[] {
    const q = this.query.trim().toLowerCase();
    return (this.data?.breeds ?? []).filter((b) => {
      const v = this.verdict(b.id);
      if (q && !b.label.toLowerCase().includes(q) && !b.id.includes(q)) return false;
      if (this.filter === 'todo') return !v;
      if (this.filter === 'right' || this.filter === 'fix') return v === this.filter;
      return true;
    });
  }

  // ---------------------------------------------------------------- editing
  set(g: Group, k: string, v: number): void {
    const spec = BS.PARAMS.find((p) => p[0] === g && p[1] === k);
    if (!this.shape || !spec || !Number.isFinite(v)) return;
    (this.shape[g] as Record<string, number>)[k] = Math.min(spec[4], Math.max(spec[3], v));
    this.changed();
  }
  setTail(kind: Shape['tail']['kind']): void {
    if (!this.shape) return;
    this.shape.tail.kind = kind;
    this.changed();
  }
  /** a parameter back to its starting value */
  reset(g: Group, k: string): void {
    if (!this.shape || !this.cur) return;
    (this.shape[g] as Record<string, unknown>)[k] = (this.start(this.cur)[g] as Record<string, unknown>)[k];
    this.changed();
  }
  fitLeg(leg: Leg): void {
    if (!this.shape) return;
    BS.fitLeg(this.shape, leg, FIT_BEND[leg]);
    this.changed();
  }
  showShape(shape: Shape): void {
    this.shape = structuredClone($state.snapshot(shape) as Shape);
    this.reframe++;
    this.changed();
  }
  toStart(): void {
    if (this.cur) this.showShape(this.start(this.cur));
  }
  toLatest(): void {
    const l = this.cur && this.latest(this.cur);
    if (l) this.showShape(l.shape);
  }
  setNotes(notes: string): void {
    this.notes = notes;
    this.changed();
  }
  changed(): void {
    if (!this.cur || !this.shape) return;
    const id = this.cur;
    const shape = $state.snapshot(this.shape) as Shape;
    const notes = this.notes;
    if (this.#timer) clearTimeout(this.#timer);
    this.#pending = () => this.#saveDraft(id, shape, notes);
    this.#timer = setTimeout(() => void this.flush(), 600);
  }
  /** save the waiting draft now: before moving to another breed, signing out or recording a version */
  async flush(): Promise<void> {
    if (this.#timer) clearTimeout(this.#timer);
    this.#timer = null;
    const job = this.#pending;
    this.#pending = null;
    if (job) await job();
  }
  /** a draft is kept while the shape is in no version (and is not the untouched starting shape), or there are notes */
  async #saveDraft(id: string, shape: Shape, notes: string): Promise<void> {
    const fresh = !this.versionOf(id, shape) && !(this.versions(id).length === 0 && shapeKey(shape) === shapeKey(this.start(id)));
    try {
      const e = await api<Entry>('PUT', `/api/drafts/${id}`, { shape: fresh ? shape : null, notes });
      this.entries = { ...this.entries, [id]: e };
    } catch (err) {
      if (err instanceof Error && !(err instanceof SignedOut)) this.message = `Draft not saved: ${err.message}`;
      else this.#fail(err);
    }
  }
  async record(verdict: Verdict): Promise<void> {
    if (!this.cur || !this.canRecord(verdict)) return;
    const id = this.cur;
    this.busy = true;
    if (this.#timer) clearTimeout(this.#timer);
    this.#timer = null;
    this.#pending = null;
    try {
      const e = await api<Entry>('POST', `/api/versions/${id}`, { shape: $state.snapshot(this.shape), verdict, notes: this.notes });
      this.entries = { ...this.entries, [id]: e };
      this.notes = '';
      this.message = '';
    } catch (err) {
      if (err instanceof Error && !(err instanceof SignedOut)) this.message = `Not recorded: ${err.message}`;
      else this.#fail(err);
    }
    this.busy = false;
  }

  setCardSide(side: 'left' | 'right'): void {
    this.cardSide = side;
    localStorage.setItem(CARD_SIDE, side);
  }
  toggleParams(): void {
    this.showParams = !this.showParams;
    localStorage.setItem(PARAMS_OPEN, this.showParams ? '1' : '0');
  }
  /** a breed's versions, at the bottom of the card */
  openVersions(id: string): void {
    if (id !== this.cur) this.open(id);
    this.showVersions = true;
  }

  toggleSliders(g: Group): void {
    this.sliders = { ...this.sliders, [g]: !this.sliders[g] };
    localStorage.setItem(SLIDERS, JSON.stringify(this.sliders));
  }

  // ---------------------------------------------------------------- dragging on the stage
  /** a handle dragged to p (in H): its parameters are solved on a copy, then only they are written back */
  /** a handle on the height scale dragged to y cm above the ground: the height, or the brisket or the loin (the legs
   * refitted to the ground) */
  dragScale(id: ScaleHandle, yCm: number): void {
    const S = this.shape;
    if (!S || !this.breed) return;
    if (id === 'scale-height') {
      const [, , , lo, hi, step] = BS.PARAMS.find((p) => p[0] === 'size' && p[1] === 'height')!;
      S.size.height = Math.round(Math.min(hi, Math.max(lo, yCm)) / step) * step;
    } else {
      const which = id === 'scale-brisket' ? 'brisket' : 'loin';
      const solved = BS.setLevel($state.snapshot(S) as Shape, this.breed.ctx, which, yCm / this.k);
      for (const g of ['trunk', 'fore', 'hind'] as const) Object.assign(S[g], solved[g]);
    }
    this.changed();
  }
  drag(id: string, p: [number, number]): void {
    const S = this.shape;
    const h = BS.HANDLES.find((x) => x.id === id);
    if (!S || !h || !this.breed) return;
    const solved = BS.dragHandle($state.snapshot(S) as Shape, this.breed.ctx, id, p);
    for (const [g, k] of h.params) (S[g] as Record<string, number>)[k] = (solved[g] as Record<string, number>)[k];
    this.changed();
  }
}

export const editor = new Editor();
