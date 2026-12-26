// Library-mode design state (runes): the loaded release mesh, the composition being built, the paint tools and the
// undo history, and the order once placed. Local to the device: only the library release and the /kiosk API.
// A breed with a part kit in the release is designed as a figure of parts instead: `kit` and
// `kitComposition` (composition 3.0) replace the mesh library and its composition; `active` is whichever is in use.
// Loaded meshes hold three.js objects, so they stay out of deep reactivity ($state.raw).
import { ApiFailure, KioskApi, apiUrl } from '@petpop/core';
import type { Breed, CompositionBody, CompositionStatus, OrderContact, PaymentMethod, Species } from '@petpop/core';
import { isBust, isHeadOnly, kitFor, loadLibrary, mirrorStamp, partFor, startingComposition, startingKitComposition, syncStamps, uploadStamps, type Composition, type Kind, type Kit,
  type KitComposition, type KitHit, type KitManifest, type KitStamp, type LoadedLibrary, type PaintHit, type Region, type ReleaseManifest } from '@petpop/scene';

export type Tab = 'shape' | 'patterns' | 'paint' | 'extras';
export type ShapeRegion = 'family' | Region;
export type Tool = 'spot' | 'brush';
export const SPOT_MM: Record<'s' | 'm' | 'l', number> = { s: 3, m: 5, l: 8 };
export const BRUSH_MM = 1.5;
export const MAX_STAMPS = 400;
export const MAX_LAYERS = 10;

let libSpecies: Species | null = null;
let release: { manifest: ReleaseManifest; url: (path: string) => string } | null = null;
let lastDab: [number, number, number] | null = null;
let lastSlot: string | null = null;
let breedPreset: unknown = null;
const libs = new Map<string, Promise<LoadedLibrary>>(); // one per mesh of the active release

function meshLibrary(meshId: string): Promise<LoadedLibrary> {
  if (!release) return Promise.reject(new Error('no release loaded'));
  if (!libs.has(meshId)) libs.set(meshId, loadLibrary(release.manifest, release.url, meshId));
  return libs.get(meshId)!;
}

// Actions are arrow functions, so a screen can hand one on as a callback (onpaint={d.paint}).
class DesignStore {
  lib = $state.raw<LoadedLibrary | null>(null);
  loading = $state(false);
  libError = $state<string | null>(null);
  strokes = $state<number[]>([]); // stamps per undo step
  tab = $state<Tab>('shape');
  region = $state<ShapeRegion>('family');
  tool = $state<Tool>('spot');
  spot = $state<'s' | 'm' | 'l'>('m');
  paintColour = $state('#1E1B1A');
  symmetry = $state(true);
  turning = $state(false);
  order = $state<CompositionStatus | null>(null);
  orderError = $state<string | null>(null);
  payError = $state<string | null>(null);
  // a figure of part kits
  kit = $state.raw<Kit | null>(null);
  // The composition being designed, of either kind. Every edit replaces it whole, and each assignment
  // re-quotes the price (requote): the setters below are the only way in.
  #composition = $state<Composition | null>(null);
  #kitComposition = $state<KitComposition | null>(null);
  get composition(): Composition | null {
    return this.#composition;
  }
  set composition(c: Composition | null) {
    this.#composition = c;
    this.requote();
  }
  get kitComposition(): KitComposition | null {
    return this.#kitComposition;
  }
  set kitComposition(c: KitComposition | null) {
    this.#kitComposition = c;
    this.requote();
  }
  active = $derived<Composition | KitComposition | null>(this.#kitComposition ?? this.#composition);
  kitMode = $derived(!!this.#kitComposition);
  /** A bust of a head-only kit: its colours are all a customer changes. */
  bust = $derived(!!this.#kitComposition && isBust(this.#kitComposition));
  /** Changed since the breed's own look (the name aside): there is something to put back. */
  touched = $state(false);
  // the price as the design stands, fetched a moment after each change
  quote = $state<Awaited<ReturnType<typeof KioskApi.quote>> | null>(null);
  #quoting: ReturnType<typeof setTimeout> | null = null;
  #quoteSeq = 0;

  /** The design changed: fetch its price a moment later (the last change in a burst wins). */
  private requote() {
    if (this.#quoting) clearTimeout(this.#quoting);
    const c = this.active;
    if (!c) {
      this.quote = null;
      return;
    }
    const seq = ++this.#quoteSeq;
    this.#quoting = setTimeout(() => {
      KioskApi.quote($state.snapshot(c) as unknown as CompositionBody)
        .then((q) => { if (seq === this.#quoteSeq) this.quote = q; })
        .catch(() => { if (seq === this.#quoteSeq) this.quote = null; });
    }, 250);
  }
  private editKit(f: (c: KitComposition) => KitComposition) {
    if (!this.kitComposition) return;
    this.kitComposition = f(this.kitComposition);
    this.touched = true;
  }
  private edit(f: (c: Composition) => Composition) {
    if (!this.composition) return;
    this.composition = f(this.composition);
    this.touched = true;
  }
  manifest = (): ReleaseManifest => release!.manifest;

  load = async (species: Species) => {
    if (libSpecies === species && release) return;
    this.loading = true;
    this.libError = null;
    try {
      const rel = await KioskApi.libraryRelease(species);
      release = { manifest: rel.manifest as unknown as ReleaseManifest, url: (path) => apiUrl(`${rel.files_url}${path}`) };
      libs.clear();
      // a release of part kits only has no whole-figure mesh to load
      const first = release.manifest.families[0]?.mesh_id ?? release.manifest.meshes[0]?.id;
      this.lib = first ? await meshLibrary(first) : null;
      libSpecies = species;
    } catch {
      this.libError = 'The parts library is not available right now.';
    } finally {
      this.loading = false;
    }
  };
  begin = async (breed: Breed) => {
    await this.load(breed.species);
    if (!release) return;
    this.touched = false;
    const k = kitFor(release.manifest as unknown as KitManifest, breed.id);
    if (k) {
      this.kit = k;
      this.kitComposition = startingKitComposition(release.manifest as unknown as KitManifest, k);
      this.composition = null;
      breedPreset = breed.preset;
      this.strokes = [];
      this.tab = isHeadOnly(k) ? 'patterns' : 'shape';
      this.order = null;
      this.orderError = null;
      return;
    }
    this.kit = null;
    this.kitComposition = null;
    if (!this.lib) {
      this.libError = 'This breed is not in the library yet.';
      return;
    }
    const c = startingComposition(release.manifest, breed);
    const l = await meshLibrary(c.mesh_id);
    syncStamps(l, []);
    breedPreset = breed.preset;
    this.lib = l;
    this.composition = c;
    this.strokes = [];
    this.tab = 'shape';
    this.region = 'family';
    this.order = null;
    this.orderError = null;
  };
  /** Back to the breed's own look: shape, colours, markings, spots and extras. The name and the open tab stay. */
  resetLook = async (breed: Breed) => {
    const [name, tab] = [this.active?.pet_name ?? '', this.tab];
    await this.begin(breed);
    if (name) this.setName(name);
    this.tab = tab;
  };
  setFamily = async (id: string) => {
    const c = this.composition;
    const fam = release?.manifest.families.find((f) => f.id === id);
    if (!c || !fam || !release) return;
    if (fam.mesh_id === c.mesh_id) return this.edit((x) => ({ ...x, family_id: id }));
    // Another mesh: its own part variants, and stamps start afresh because they live on the mesh.
    const l = await meshLibrary(fam.mesh_id);
    syncStamps(l, []);
    const parts: Composition['parts'] = {};
    for (const r of Object.keys(fam.default_parts) as Region[]) {
      const pid = partFor(release.manifest, r, breedPreset, fam.default_parts[r], fam.mesh_id);
      if (pid) parts[r] = pid;
    }
    const mesh = release.manifest.meshes.find((x) => x.id === fam.mesh_id);
    const base = mesh?.texture && mesh.coat_hex ? mesh.coat_hex.toUpperCase() : c.base_colour; // untinted on a textured mesh
    this.lib = l;
    this.composition = { ...c, family_id: id, mesh_id: fam.mesh_id, parts, stamps: [], base_colour: base };
    this.touched = true;
    this.strokes = [];
  };
  setPart = (r: Region, id: string) => this.edit((c) => ({ ...c, parts: { ...c.parts, [r]: id } }));
  setBase = (hex: string) => this.edit((c) => ({ ...c, base_colour: hex }));
  toggleLayer = (pid: string) => {
    this.edit((c) => {
      if (c.layers.some((l) => l.pattern_id === pid)) return { ...c, layers: c.layers.filter((l) => l.pattern_id !== pid) };
      if (c.layers.length >= MAX_LAYERS) return c;
      const p = this.manifest().pattern_layers.find((x) => x.id === pid)!;
      return { ...c, layers: [...c.layers, { pattern_id: pid, coverage: p.coverage.default, colour: p.default_colour }] };
    });
  };
  setCoverage = (pid: string, coverage: number) => this.edit((c) => ({ ...c, layers: c.layers.map((l) => (l.pattern_id === pid ? { ...l, coverage } : l)) }));
  setLayerColour = (pid: string, hex: string) => this.edit((c) => ({ ...c, layers: c.layers.map((l) => (l.pattern_id === pid ? { ...l, colour: hex } : l)) }));
  /** The extras, one per socket, on whichever figure is being designed (a figure of parts too). */
  private toggledShells(shells: { part_id: string; colour: string }[], partId: string) {
    if (shells.some((s) => s.part_id === partId)) return shells.filter((s) => s.part_id !== partId);
    const item = this.manifest().shell_parts.find((s) => s.id === partId)!;
    const sameSocket = new Set(this.manifest().shell_parts.filter((s) => s.socket === item.socket).map((s) => s.id));
    return [...shells.filter((s) => !sameSocket.has(s.part_id)), { part_id: partId, colour: item.default_colour }];
  }
  toggleShell = (partId: string) => {
    if (this.kitMode) return this.editKit((c) => ({ ...c, shells: this.toggledShells(c.shells ?? [], partId) }));
    this.edit((c) => ({ ...c, shells: this.toggledShells(c.shells, partId) }));
  };
  setShellColour = (partId: string, hex: string) => {
    const recolour = <T extends { part_id: string; colour: string }>(xs: T[]) => xs.map((s) => (s.part_id === partId ? { ...s, colour: hex } : s));
    if (this.kitMode) return this.editKit((c) => ({ ...c, shells: recolour(c.shells ?? []) }));
    this.edit((c) => ({ ...c, shells: recolour(c.shells) }));
  };
  setEyes = (hex: string) => (this.kitMode ? this.editKit((c) => ({ ...c, eye_colour: hex })) : this.edit((c) => ({ ...c, eye_colour: hex })));
  setNose = (hex: string) => (this.kitMode ? this.editKit((c) => ({ ...c, nose_colour: hex })) : this.edit((c) => ({ ...c, nose_colour: hex })));
  setName = (name: string) => {
    const before = this.touched;
    if (this.kitMode) this.editKit((c) => ({ ...c, pet_name: name.slice(0, 24) }));
    else this.edit((c) => ({ ...c, pet_name: name.slice(0, 24) }));
    this.touched = before; // a name is not a change of look
  };

  // ---- a figure of part kits: the parts, the torso's shape, the pose, the colours and markings
  setKitVariant = (kind: Kind, variant: string) => this.editKit((c) => ({ ...c, variants: { ...c.variants, [kind]: variant } }));
  setTorso = (variant: string, presetId: string) => this.editKit((c) => ({ ...c, variants: { ...c.variants, torso: variant }, preset_id: presetId }));
  setPose = (poseId: string) => this.editKit((c) => ({ ...c, pose_id: poseId }));
  setKitColour = (which: 'base' | 'secondary' | 'tertiary', hex: string, name?: string) => {
    this.editKit((c) => ({ ...c, texture: { ...c.texture, [which]: { name: name ?? null, hex } } }));
  };
  /** A marking's own colour: the head's artwork options (brows, ears, ...) each take one. */
  setMarkingColour = (marking: string, hex: string, name?: string) => {
    this.editKit((c) => ({ ...c, texture: { ...c.texture, colours: { ...(c.texture.colours ?? {}), [marking]: { name: name ?? null, hex } } } }));
  };
  /** An artwork's size, 0 to 1: the kiosk and the print draw it at this size. */
  setArtworkSize = (name: string, size: number) => {
    const s = Math.min(1, Math.max(0, Math.round(size * 100) / 100));
    this.editKit((c) => ({ ...c, texture: { ...c.texture, sizes: { ...(c.texture.sizes ?? {}), [name]: s } } }));
  };
  toggleMarking = (name: string) => {
    this.editKit((c) => {
      const has = c.texture.markings.includes(name);
      return { ...c, texture: { ...c.texture, markings: has ? c.texture.markings.filter((m) => m !== name) : [...c.texture.markings, name].slice(0, 20) } };
    });
  };
  /** The release's file URL, for the figure of parts' meshes and masks. */
  fileUrl = (path: string) => release!.url(path);
  kitManifest = () => release!.manifest as unknown as KitManifest;

  /** A spot or dab on a figure of parts: on the part it landed on, in that part's own frame. */
  private paintKit(hit: KitHit & { dragging: boolean }) {
    const c = this.kitComposition;
    const have = c?.stamps ?? [];
    if (!c || have.length >= MAX_STAMPS) return;
    const r = this.tool === 'brush' ? BRUSH_MM : SPOT_MM[this.spot];
    if (this.tool === 'spot' && hit.dragging) return;
    if (this.tool === 'brush' && hit.dragging && lastDab && lastSlot === hit.slot) {
      const d = Math.hypot(hit.p[0] - lastDab[0], hit.p[1] - lastDab[1], hit.p[2] - lastDab[2]);
      if (d < r * 0.6) return;
    }
    lastDab = hit.p;
    lastSlot = hit.slot;
    const first: KitStamp = { slot: hit.slot, p: hit.p, r, colour: this.paintColour };
    const add = [first];
    const leg = hit.slot.startsWith('front_') || hit.slot.startsWith('hind_');
    if (this.symmetry && (leg || Math.abs(hit.p[0]) > r * 0.5)) add.push(mirrorStamp(first));
    const stamps = add.slice(0, MAX_STAMPS - have.length);
    const s = this.strokes;
    this.strokes = hit.dragging && s.length ? [...s.slice(0, -1), s[s.length - 1] + stamps.length] : [...s, stamps.length];
    this.kitComposition = { ...c, stamps: [...have, ...stamps] };
    this.touched = true;
  }
  paint = (hit: PaintHit | (KitHit & { dragging: boolean })) => {
    if (this.kitMode) return this.paintKit(hit as KitHit & { dragging: boolean });
    if (!('p' in hit) || 'slot' in hit) return;
    const l = this.lib;
    const c = this.composition;
    if (!l || !c || c.stamps.length >= MAX_STAMPS) return;
    const r = this.tool === 'brush' ? BRUSH_MM : SPOT_MM[this.spot];
    if (this.tool === 'spot' && hit.dragging) return;
    if (this.tool === 'brush' && hit.dragging && lastDab) {
      const d = Math.hypot(hit.p[0] - lastDab[0], hit.p[1] - lastDab[1], hit.p[2] - lastDab[2]);
      if (d < r * 0.6) return;
    }
    lastDab = hit.p;
    const add = [{ p: hit.p, r, colour: this.paintColour }];
    if (this.symmetry && Math.abs(hit.p[0]) > r * 0.5) add.push({ p: [-hit.p[0], hit.p[1], hit.p[2]] as [number, number, number], r, colour: this.paintColour });
    const stamps = add.slice(0, MAX_STAMPS - c.stamps.length);
    for (const s of stamps) l.stamps.add(s);
    uploadStamps(l);
    const s = this.strokes;
    this.strokes = hit.dragging && s.length ? [...s.slice(0, -1), s[s.length - 1] + stamps.length] : [...s, stamps.length];
    this.composition = { ...c, stamps: [...c.stamps, ...stamps] };
    this.touched = true;
  };
  undo = () => {
    const k = this.kitComposition;
    if (k) {
      if (!this.strokes.length) return;
      const have = k.stamps ?? [];
      this.kitComposition = { ...k, stamps: have.slice(0, have.length - this.strokes[this.strokes.length - 1]) };
      this.strokes = this.strokes.slice(0, -1);
      return;
    }
    const l = this.lib;
    const c = this.composition;
    if (!l || !c || !this.strokes.length) return;
    const stamps = c.stamps.slice(0, c.stamps.length - this.strokes[this.strokes.length - 1]);
    syncStamps(l, stamps);
    this.composition = { ...c, stamps };
    this.strokes = this.strokes.slice(0, -1);
  };
  placeOrder = async (sessionId: string | null, contact: OrderContact | null = null) => {
    if (!this.active) return;
    this.orderError = null;
    try {
      const sid = sessionId ?? (await KioskApi.createSession()).session_id;
      const created = await KioskApi.createComposition(sid, this.active as unknown as CompositionBody);
      await KioskApi.exportComposition(created.composition_id, contact);
      this.order = await KioskApi.composition(created.composition_id);
    } catch (e) {
      this.orderError = e instanceof ApiFailure && e.status === 422
        ? (typeof e.detail === 'string' ? e.detail : 'This design uses parts that are no longer in the library.')
        : 'We could not place the order. Please ask a member of staff.';
    }
  };
  // Payment for the order: start one (PayNow QR or card checkout), or with the fake provider, simulate it.
  pay = async (method: PaymentMethod) => {
    if (!this.order) return;
    this.payError = null;
    try {
      await KioskApi.createPayment(this.order.composition_id, method);
      await this.refreshOrder();
    } catch (e) {
      this.payError = e instanceof ApiFailure && e.status === 502 ? 'Payment is not available right now. Please pay at the counter.' : 'We could not start the payment. Please try again.';
    }
  };
  /** The print could not be prepared: prepare it again. The order keeps its ticket, contact and payment. */
  retryOrder = async () => {
    if (!this.order) return;
    this.orderError = null;
    try {
      await KioskApi.exportComposition(this.order.composition_id);
      this.order = await KioskApi.composition(this.order.composition_id);
    } catch {
      this.orderError = 'We could not try again. Please ask a member of staff.';
    }
  };
  simulatePay = async () => {
    if (!this.order) return;
    await KioskApi.simulatePayment(this.order.composition_id);
    await this.refreshOrder();
  };
  refreshOrder = async () => {
    if (!this.order) return;
    try {
      // a pending payment is checked with the provider first (the webhook may not have arrived)
      if (this.order.payment?.status === 'pending') await KioskApi.payment(this.order.composition_id);
      this.order = await KioskApi.composition(this.order.composition_id);
    } catch {
      /* the offline overlay handles a dropped API */
    }
  };
  reset = () => {
    lastDab = null;
    lastSlot = null;
    if (this.lib) syncStamps(this.lib, []);
    this.composition = null;
    this.kit = null;
    this.kitComposition = null;
    this.touched = false;
    this.strokes = [];
    this.tab = 'shape';
    this.region = 'family';
    this.tool = 'spot';
    this.spot = 'm';
    this.paintColour = '#1E1B1A';
    this.symmetry = true;
    this.turning = false;
    this.order = null;
    this.orderError = null;
    this.payError = null;
  };
}

const design = new DesignStore();
export const useDesign = () => design;
