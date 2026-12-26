// The part library: the kits of a species, the breed open in the rigging workbench, what is selected
// in it, and the edits (saved as they are made, so a closed tab loses nothing).
import { ApiFailure, StudioApi } from '@petpop/core';
import type { Part, PartKit, PartKitSummary, Pose, Species } from '@petpop/core';
import { PAIRS, mirrorAttachment, mirrorOffset, type AttachmentData, type JointData, type Kind, type Slot, type SocketOffset } from '@petpop/scene';

export type Preset = NonNullable<Part['presets']>[number];

type Vec3 = [number, number, number];

export type Target = { type: 'slot'; slot: Slot } | { type: 'part'; partId: string };
export type View = 'assembled' | 'part';
type Texture = NonNullable<PartKit['texture']>;

const message = (e: unknown) =>
  e instanceof ApiFailure ? (e.status === 403 ? 'Your role cannot do that.' : typeof e.detail === 'string' ? e.detail : JSON.stringify(e.detail)) : 'Something went wrong.';

type Rig = Parameters<typeof StudioApi.editPartRig>[3];
type Setup = Parameters<typeof StudioApi.partKitSetup>[2];

const plain = <T>(x: T): T => JSON.parse(JSON.stringify(x));
/** The same to a millionth: the server makes axes unit length again, which moves the last digits. */
const same = (a: unknown, b: unknown) => {
  const round = (x: unknown) => JSON.stringify(x ?? null, (_, v) => (typeof v === 'number' ? Math.round(v * 1e6) / 1e6 : v));
  return round(a) === round(b);
};
/** What the workbench can change in a kit (not its meshes, masks or versions). */
const editable = (k: PartKit) => ({
  defaults: k.defaults, allowed: k.allowed, poses: k.poses, default_pose: k.default_pose, symmetry: k.symmetry, texture: k.texture,
  parts: k.parts.map((p) => [p.part_id, p.joint, p.attachments, p.limits, p.stretch, p.stretch_edited, p.presets]),
});
/** A torso's presets as they are sent: a stretch that is only the torso's own is left to follow it. */
const presetsOf = (p: Part) => (p.presets ?? []).map((x) => (x.preset_id === 'default' || same(x.stretch, p.stretch) ? { ...x, stretch: null } : x));
const MAX_UNDO = 50;

class Parts {
  species = $state<Species>('dog');
  kits = $state<PartKitSummary[]>([]);
  // deep: the workbench edits the kit in place (attachments, joints, presets) and the views follow
  kit = $state<PartKit | null>(null);
  target = $state<Target>({ type: 'slot', slot: 'front_left' });
  view = $state<View>('assembled');
  gizmo = $state<'translate' | 'rotate'>('translate');
  clay = $state(false); // show parts in plain clay instead of their own textures
  preview = $state<Partial<Record<Kind, string>>>({}); // the variant shown per kind (defaults otherwise)
  poseId = $state<string | null>(null); // the pose previewed
  scale = $state(true); // fit uploads to the breed's size guess (parts exported one at a time are not in proportion)
  busy = $state(false);
  error = $state<string | null>(null);
  notice = $state<string | null>(null);

  // Every edit is saved as it is made, so undo sends the kit as it was before the edit. `server` is the kit as the
  // server last answered (the kit on screen can be ahead of it while something is dragged).
  private server: PartKit | null = null;
  private history = $state.raw<PartKit[]>([]);
  canUndo = $derived(this.history.length > 0);

  /** The server's answer to an edit; `undoable` keeps the kit before it, `show` is off while a newer edit is on screen. */
  private took(r: PartKit, undoable = true, show = true) {
    const before = this.server;
    // a texture cannot be taken away again once there is one, so giving a breed its first is not undone
    if (undoable && before && !same(editable(before), editable(r)) && !(r.texture && !before.texture)) this.history = [...this.history, before].slice(-MAX_UNDO);
    this.server = plain(r);
    if (show) this.kit = r;
  }
  /** Put the kit back to how it was before the last edit: what differs is sent, and nothing else. */
  async undo() {
    const to = this.history[this.history.length - 1];
    const now = this.server;
    if (!to || !now || this.busy || this.presetsSaving) return;
    const [species, breed] = [to.species, to.breed_id];
    const ok = await this.run(async () => {
      let r = now;
      for (const p of to.parts) {
        const was = now.parts.find((x) => x.part_id === p.part_id);
        if (!was) continue;
        // a rig nobody had edited was the first guess: ask for that again, so it is not marked as edited
        if (was.edited && !p.edited) r = await StudioApi.reguessPart(species, breed, p.part_id);
        const at = r.parts.find((x) => x.part_id === p.part_id) ?? was;
        const rig: Rig = {};
        if (p.joint && !same(p.joint, at.joint)) rig.joint = p.joint;
        if (p.attachments && !same(p.attachments, at.attachments)) rig.attachments = p.attachments;
        if (p.limits && !same(p.limits, at.limits)) rig.limits = p.limits;
        if (Object.keys(rig).length) r = await StudioApi.editPartRig(species, breed, p.part_id, rig);
      }
      const body: Setup = {};
      if (!same(to.defaults, r.defaults)) body.defaults = to.defaults;
      if (!same(to.allowed, r.allowed)) body.allowed = to.allowed;
      if (!same(to.poses, r.poses)) body.poses = to.poses;
      if (to.default_pose !== r.default_pose) body.default_pose = to.default_pose;
      if (to.symmetry !== r.symmetry) body.symmetry = to.symmetry;
      if (to.texture && !same(to.texture, r.texture)) body.texture = to.texture;
      const stretch: NonNullable<Setup['stretch']> = {};
      const presets: NonNullable<Setup['presets']> = {};
      for (const p of to.parts) {
        const at = r.parts.find((x) => x.part_id === p.part_id);
        if (!at) continue;
        if (!same([p.stretch, p.stretch_edited], [at.stretch, at.stretch_edited])) stretch[`${p.kind}/${p.variant}`] = p.stretch_edited ? p.stretch : null;
        if (p.kind === 'torso' && !same(presetsOf(p), presetsOf(at))) presets[`torso/${p.variant}`] = presetsOf(p);
      }
      if (Object.keys(stretch).length) body.stretch = stretch;
      if (Object.keys(presets).length) body.presets = presets;
      return Object.keys(body).length ? StudioApi.partKitSetup(species, breed, body) : r;
    });
    if (this.kit?.breed_id !== breed || this.kit.species !== species) return; // another kit was opened meanwhile
    if (!ok) return this.reload(); // part of it may be done: show what is; the step stays to try again
    this.history = this.history.slice(0, -1);
    this.took(ok, false);
    if (this.poseId && !ok.poses.some((p) => p.pose_id === this.poseId)) this.poseId = null;
    this.notice = 'Last change undone';
  }

  private async run<T>(f: () => Promise<T>): Promise<T | null> {
    this.busy = true;
    this.error = null;
    try {
      return await f();
    } catch (e) {
      this.error = message(e);
      return null;
    } finally {
      this.busy = false;
    }
  }

  torso = $derived(this.kit?.parts.find((p) => p.kind === 'torso' && p.variant === this.variantOf('torso')) ?? null);
  /** The variant shown: the one picked to preview, else the previewed pose's own (sitting folds the hind legs), else
   *  the default. */
  variantOf(kind: Kind): string {
    return this.preview[kind] ?? this.pose?.variants?.[kind] ?? this.kit?.defaults[kind] ?? 'default';
  }
  /** Whether a customer may choose this variant on this breed. */
  allowed(kind: Kind, variant: string): boolean {
    return (this.kit?.allowed?.[kind] ?? []).includes(variant);
  }
  async setAllowed(kind: Kind, variant: string, on: boolean) {
    const now = (this.kit?.allowed?.[kind] ?? []).filter((v) => v !== variant);
    await this.setup({ allowed: { [kind]: on ? [...now, variant] : now } });
  }
  /** A part's stretch on this breed; null puts the size guess back. */
  async setStretch(part: Part, s: Vec3 | null) {
    await this.setup({ stretch: { [`${part.kind}/${part.variant}`]: s } });
  }

  /** The breed's default texture configuration: colours, pattern, markings (saved as it is changed). */
  async setTexture(t: Texture) {
    await this.setup({ texture: t });
  }

  // ---- torso presets: the customers' shape choices, each a stretch and socket offsets
  presetId = $state<string>('default'); // the preset previewed
  presets = $derived<Preset[]>(this.torso?.presets ?? []);
  preset = $derived<Preset | null>(this.presets.find((p) => p.preset_id === this.presetId) ?? this.presets[0] ?? null);
  torsoStretch = $derived(this.preset?.stretch ?? this.torso?.stretch ?? null);
  /** Socket edits go to this breed's preset offsets when the torso is shared (its sockets are every breed's) or the
   *  preset is not the default; otherwise to the torso's own sockets. */
  offsetMode = $derived(!!this.torso && !!this.preset && this.kit?.breed_id !== 'shared'
    && (this.preset.preset_id !== 'default' || !!this.torso.shared));
  // Preset edits apply to the kit here at once and are sent one save at a time in the order they were made, so quick
  // edits (a rename, then a stretch) never overwrite each other and each is a step of its own to undo; the server's
  // answer is shown once nothing is waiting.
  private presetsSaving = false;
  private presetsQueue: { variant: string; presets: Preset[] }[] = [];
  private async savePresets(next: Preset[]) {
    const t = this.torso;
    if (!t) return;
    t.presets = next;
    this.presetsQueue.push({ variant: t.variant, presets: plain(t.presets) });
    if (this.presetsSaving) return;
    this.presetsSaving = true;
    try {
      while (this.presetsQueue.length && this.kit) {
        const e = this.presetsQueue.shift()!;
        const body = { presets: { [`torso/${e.variant}`]: e.presets } } as never;
        const r = await this.run(() => StudioApi.partKitSetup(this.species, this.kit!.breed_id, body));
        if (r) this.took(r, true, !this.presetsQueue.length);
      }
    } finally {
      this.presetsQueue = [];
      this.presetsSaving = false;
    }
  }
  async addPreset() {
    const now = this.presets;
    let n = now.length;
    while (now.some((p) => p.preset_id === `preset_${n}`)) n++;
    const base = this.preset;
    const added: Preset = { preset_id: `preset_${n}`, label: `Preset ${n}`, stretch: base?.stretch ? [...base.stretch] : null, sockets: JSON.parse(JSON.stringify(base?.sockets ?? {})) };
    this.presetId = added.preset_id;
    await this.savePresets([...now, added]);
  }
  async removePreset(id: string) {
    if (id === 'default') return;
    this.presetId = 'default';
    await this.savePresets(this.presets.filter((p) => p.preset_id !== id));
  }
  async renamePreset(id: string, label: string) {
    if (label.trim()) await this.savePresets(this.presets.map((p) => (p.preset_id === id ? { ...p, label: label.trim() } : p)));
  }
  /** The previewed preset's stretch: the default's is the torso variant's own. */
  async setPresetStretch(s: Vec3 | null) {
    const t = this.torso, p = this.preset;
    if (!t || !p) return;
    if (p.preset_id === 'default') await this.setStretch(t, s);
    else await this.savePresets(this.presets.map((x) => (x.preset_id === p.preset_id ? { ...x, stretch: s } : x)));
  }
  /** Live, unsaved: a socket's offset in the previewed preset, mirrored to its pair and kept on the centre line for
   *  the head and tail by symmetry. saveOffsets() sends it. */
  setOffset(slot: Slot, off: { translate: number[]; rotate: number[] }) {
    const p = this.preset;
    if (!p) return;
    const sym = this.kit?.symmetry ?? true;
    const fixed = sym && (slot === 'head' || slot === 'tail') ? { translate: [0, off.translate[1], off.translate[2]], rotate: [off.rotate[0], 0, 0] } : off;
    const sockets = { ...(p.sockets ?? {}), [slot]: fixed } as Record<string, SocketOffset>;
    const pair = PAIRS[slot];
    if (sym && pair) sockets[pair] = mirrorOffset(fixed);
    p.sockets = sockets as never;
  }
  async saveOffsets() {
    await this.savePresets(this.presets);
  }
  partOf(kind: Kind): Part | null {
    return this.kit?.parts.find((p) => p.kind === kind && p.variant === this.variantOf(kind)) ?? null;
  }
  selectedPart = $derived.by<Part | null>(() => {
    const t = this.target;
    return t.type === 'part' ? this.kit?.parts.find((p) => p.part_id === t.partId) ?? null : null;
  });
  pose = $derived<Pose | null>(this.kit?.poses.find((p) => p.pose_id === (this.poseId ?? this.kit?.default_pose)) ?? null);

  async loadKits() {
    const r = await this.run(() => StudioApi.partKits(this.species));
    if (r) this.kits = r.items;
  }
  async upload(files: File[]) {
    const r = await this.run(() => StudioApi.uploadParts(this.species, files, undefined, this.scale));
    if (r) {
      this.notice =
        `${r.items.length} part${r.items.length === 1 ? '' : 's'} for ${r.breeds.join(', ') || 'no breed'}` +
        (r.skipped.length ? `; skipped: ${r.skipped.join('; ')}` : '') +
        (r.notes?.length ? `. ${r.notes.join('; ')}` : '');
      await this.loadKits();
    }
    return r;
  }
  async open(breedId: string) {
    const r = await this.run(() => StudioApi.partKit(this.species, breedId));
    if (r) {
      this.history = [];
      this.took(r, false);
      this.preview = {};
      this.poseId = null;
      this.presetId = 'default';
      this.target = { type: 'slot', slot: 'front_left' };
      this.bustOriginal = false;
      await this.syncBustTexture();
    }
    return !!r;
  }
  select(t: Target) {
    this.target = t;
    this.view = t.type === 'part' ? 'part' : 'assembled';
  }

  /** Live, unsaved: the viewport shows a drag as it happens; save() sends it. Symmetry mirrors a slot to its pair and
   *  keeps the head and tail slots, and the head's and tail's pivots, on the centre line. */
  setAttachment(slot: Slot, a: AttachmentData) {
    const t = this.torso;
    if (!t?.attachments) return;
    const sym = this.kit?.symmetry ?? true;
    const fixed = sym && (slot === 'head' || slot === 'tail') ? { ...a, position: [0, a.position[1], a.position[2]], axis: [0, a.axis[1], a.axis[2]] } : a;
    const next = { ...t.attachments, [slot]: fixed } as NonNullable<Part['attachments']>;
    const pair = PAIRS[slot];
    if (sym && pair) next[pair] = mirrorAttachment(fixed) as never;
    t.attachments = next;
  }
  setJoint(partId: string, j: JointData) {
    const p = this.kit?.parts.find((x) => x.part_id === partId);
    if (!p) return;
    const sym = this.kit?.symmetry ?? true;
    p.joint = (sym && (p.kind === 'head' || p.kind === 'tail') ? { ...j, pivot: [0, j.pivot[1], j.pivot[2]], axis: [0, j.axis[1], j.axis[2]] } : j) as never;
  }

  async save(partId: string, patch: Parameters<typeof StudioApi.editPartRig>[3]) {
    if (!this.kit) return;
    const r = await this.run(() => StudioApi.editPartRig(this.species, this.kit!.breed_id, partId, patch));
    if (r) this.took(r);
  }
  async saveTorso() {
    const t = this.torso;
    if (t?.attachments) await this.save(t.part_id, { attachments: t.attachments });
  }
  async saveJoint(partId: string) {
    const p = this.kit?.parts.find((x) => x.part_id === partId);
    if (p?.joint) await this.save(partId, { joint: p.joint });
  }
  async reguess(partId: string) {
    if (!this.kit) return;
    const r = await this.run(() => StudioApi.reguessPart(this.species, this.kit!.breed_id, partId));
    if (r) this.took(r);
  }
  async setup(body: Setup, undoable = true) {
    if (!this.kit) return;
    const r = await this.run(() => StudioApi.partKitSetup(this.species, this.kit!.breed_id, body));
    if (r) this.took(r, undoable);
  }
  /** A head-only kit is shown as a bust, painted with its colour regions. */
  bust = $derived(this.kit?.scope === 'head');
  bustOriginal = $state(false); // show the bust in the head's own generated texture instead of its regions
  bustEye = $state('#3B2412'); // preview colours for the eyes and nose (the customer picks them)
  bustNose = $state('#1E1B1A');
  bustShow = $state<string[]>([]); // markings shown on the bust for review only, not switched on in the kit's texture
  headLayout = $derived(this.kit?.parts.find((p) => p.kind === 'head')?.uv_layout ?? null);
  private async reload() {
    if (!this.kit) return;
    const r = await this.run(() => StudioApi.partKit(this.species, this.kit!.breed_id));
    if (r) this.took(r, false);
  }
  /** The texture a bust's masks need (as derive_head_regions sets it): the pattern `markings` while that mask exists
   *  (the painter paints only the masks the texture names), a colour B for it and a colour C for `markings_c`. */
  regionTexture(t: Texture | null | undefined): Texture {
    const names = (this.headLayout && this.kit?.masks?.[this.headLayout]) || [];
    const next: Texture = { ...(t ?? { base: { name: null, hex: '#C8763A' }, secondary: null, tertiary: null, pattern: null, markings: [], colours: {}, sizes: {} }) };
    next.pattern = names.includes('markings') ? 'markings' : next.pattern === 'markings' ? 'solid' : next.pattern ?? 'solid';
    if (names.includes('markings') && !next.secondary) next.secondary = { name: 'white', hex: '#EFE6D9' };
    if (names.includes('markings_c') && !next.tertiary) next.tertiary = { name: 'black', hex: '#3B2412' };
    return next;
  }
  private async syncBustTexture() {
    if (!this.bust || !this.kit?.texture) return;
    const next = this.regionTexture(this.kit.texture);
    if (JSON.stringify(next) !== JSON.stringify(this.kit.texture)) await this.setup({ texture: next }, false); // not the curator's edit
  }
  /** Add or replace one of the head's region masks: a PNG, white where the region is, on the head's UVs. */
  async putMask(name: string, file: File) {
    const layout = this.headLayout;
    if (!this.kit || !layout) return;
    const named = new File([file], `${layout}__${name}.png`, { type: file.type || 'image/png' });
    const r = await this.run(() => StudioApi.uploadParts(this.species, [named], undefined, this.scale));
    if (!r) return;
    if (r.skipped.length) {
      this.error = r.skipped.join('; ');
      return;
    }
    await this.reload();
    await this.syncBustTexture();
    this.notice = `Mask ${name} saved on ${layout}`;
  }
  async removeMask(name: string) {
    const layout = this.headLayout;
    if (!this.kit || !layout) return;
    const r = await this.run(() => StudioApi.deletePartMask(this.species, this.kit!.breed_id, layout, name));
    if (r) {
      this.took(r, false);
      await this.syncBustTexture();
      this.notice = `Mask ${name} removed`;
    }
  }
  async commit() {
    if (!this.kit) return;
    const r = await this.run(() => StudioApi.commitPartKit(this.species, this.kit!.breed_id));
    if (r) {
      this.took(r, false);
      this.notice = `Committed ${r.breed_label} kit version ${r.version}`;
    }
  }
}

const parts = new Parts();
export const useParts = () => parts;
