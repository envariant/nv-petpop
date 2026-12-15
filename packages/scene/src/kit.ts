// Figures of part kits in the customer app (decisions 133 to 135): the kits a release carries, the composition 3.x
// a customer builds from one (a bust of a head-only kit, decision 150), where each part goes, and which masks paint it. The twin of
// petpop_library/composition.py (check_kit, sample_kit) and petpop_library/kit_figure.py (variants_for, mask_layers);
// the painting itself is kitPaint.ts.
import * as THREE from 'three';
import { paintOrder, type Artwork } from './artwork';
import { SLOTS, SLOT_KIND, placement, type AttachmentData, type JointData, type Kind, type PoseData, type Slot, type SocketOffset, type Vec3 } from './parts';

export interface KitColour { name?: string | null; hex: string }
export interface KitTexture { base: KitColour; secondary?: KitColour | null; tertiary?: KitColour | null; pattern?: string | null; markings: string[]; colours?: Record<string, KitColour>;
  /** An artwork's size, 0 to 1, by name (decision 196); one not named is drawn at its default. */
  sizes?: Record<string, number> }
export interface KitPreset { preset_id: string; label: string; stretch: Vec3; sockets?: Partial<Record<Slot, SocketOffset>> }
export interface KitPart {
  part_id: string; kind: Kind; variant: string; label: string; mesh: { file: string; sha256: string; tris: number }; uv_layout?: string;
  shared?: boolean; stretch?: Vec3; joint?: JointData; attachments?: Record<Slot, AttachmentData>; presets?: KitPreset[];
}
export interface KitPose extends PoseData { pose_id: string; label: string; variants?: Partial<Record<Kind, string>> }
/** A kit as a release 3.x carries it (data/schema/part_kit.schema.json, kit-3 or kit-4, plus its breed's label);
 *  scope `head` is a head-only kit, ordered as a bust (decision 150). */
export interface Kit {
  kit_version: string; scope?: 'figure' | 'head'; species: 'dog' | 'cat'; breed_id: string; label: string; version: number; parts: KitPart[];
  defaults: Record<Kind, string>; allowed?: Partial<Record<Kind, string[]>>; poses: KitPose[]; default_pose: string; texture?: KitTexture | null;
  /** The breed's thumbnail, its default design rendered when the release was packed (release 3.3, decision 210). */
  thumbnail?: string;
}
export interface KitMask { uv_layout: string; name: string; file: string }
export interface KitShellItem { id: string; name: string; socket: string; kind: string; mesh: string; default_colour: string; thumbnail: string }
/** A head template's vector map (release 3.2, decision 196): what its artworks are drawn on. */
export interface KitMap { uv_layout: string; file: string }
export interface KitManifest {
  release_version: string; species: 'dog' | 'cat'; kits?: Kit[]; masks?: KitMask[]; shell_parts?: KitShellItem[];
  maps?: KitMap[]; artworks?: Artwork[];
}
/** A spot or brush dab on one part, in that part's own frame (mm, before it is stretched and placed), decision 139. */
export interface KitCompositionStamp { slot: Slot | 'torso'; p: [number, number, number]; r: number; colour: string }
/** Composition 3.0 or 3.1 (data/schema/composition3.schema.json): 3.1 names its form; a bust has its head variant
 *  alone and no shape, pose, extras or spots. */
export interface KitComposition {
  composition_version: '3.0' | '3.1'; form?: 'figure' | 'bust'; species: 'dog' | 'cat'; release_version: string; breed_id: string; kit_version: number;
  variants: Partial<Record<Kind, string>> & { head: string }; preset_id?: string; pose_id?: string; texture: KitTexture; pet_name?: string; eye_colour?: string; nose_colour?: string;
  shells?: { part_id: string; colour: string }[]; stamps?: KitCompositionStamp[];
}

export const kitFor = (m: KitManifest, breedId: string): Kit | null => m.kits?.find((k) => k.breed_id === breedId) ?? null;
/** A head-only kit (decision 150): its figures are busts. */
export const isHeadOnly = (kit: Kit): boolean => kit.scope === 'head';
export const isBust = (c: KitComposition): boolean => c.form === 'bust';
export const EYE = 'eye';
export const NOSE = 'nose';

/** A texture's own marking colours (decision 194) and artwork sizes (decision 196), copied, or nothing when it has none. */
export const ownColours = (t: KitTexture): { colours?: Record<string, KitColour>; sizes?: Record<string, number> } => ({
  ...(t.colours && Object.keys(t.colours).length ? { colours: Object.fromEntries(Object.entries(t.colours).map(([k, v]) => [k, { ...v }])) } : {}),
  ...(t.sizes && Object.keys(t.sizes).length ? { sizes: { ...t.sizes } } : {}),
});

/** The artwork of this name a kit's head template can draw (decision 196): the release has the template's map and the
 *  artwork. Both the kiosk and the print draw then (Release.artwork_mask); otherwise the mask file paints it. */
export const artworkOf = (m: KitManifest, layout: string, name: string): { art: Artwork; map: KitMap } | null => {
  const map = m.maps?.find((x) => x.uv_layout === layout);
  const art = map && m.artworks?.find((a) => a.name === name);
  return map && art ? { art, map } : null;
};

/** The composition a customer starts from: the kit's defaults, the standard shape, the default pose, the breed's
 *  texture; for a head-only kit, a bust of its default head (sample_kit). */
export function startingKitComposition(m: KitManifest, kit: Kit): KitComposition {
  const t = kit.texture ?? { base: { name: null, hex: '#C8763A' }, markings: [] };
  const common = {
    species: kit.species, release_version: m.release_version, breed_id: kit.breed_id, kit_version: kit.version,
    texture: { base: { ...t.base }, secondary: t.secondary ? { ...t.secondary } : null, tertiary: t.tertiary ? { ...t.tertiary } : null,
      pattern: t.pattern ?? null, markings: [...(t.markings ?? [])], ...ownColours(t) },
    eye_colour: '#3B2412', nose_colour: '#1E1B1A',
  };
  if (isHeadOnly(kit)) return { composition_version: '3.1', form: 'bust', ...common, variants: { head: kit.defaults.head } };
  return { composition_version: '3.0', ...common, variants: { ...kit.defaults }, preset_id: 'default', pose_id: kit.default_pose, shells: [], stamps: [] };
}

/** The variants a customer may pick per kind on this breed (the defaults included). */
export function offered(kit: Kit, kind: Kind): string[] {
  return kit.allowed?.[kind] ?? kit.parts.filter((p) => p.kind === kind).map((p) => p.variant);
}
export const partOf = (kit: Kit, kind: Kind, variant: string): KitPart | undefined => kit.parts.find((p) => p.kind === kind && p.variant === variant);
export const presetsOf = (kit: Kit, torsoVariant: string): KitPreset[] => partOf(kit, 'torso', torsoVariant)?.presets ?? [];

/** Variants the pose swaps in win (a sitting pose folds the hind legs), decision 134. */
export function effectiveVariants(kit: Kit, c: KitComposition): Record<Kind, string> {
  const pose = kit.poses.find((p) => p.pose_id === c.pose_id);
  return { ...c.variants, ...(pose?.variants ?? {}) } as Record<Kind, string>;
}

export interface PlacedPart { slot: Slot | 'torso'; part: KitPart; matrix: THREE.Matrix4 }

/** Where every part goes (petpop_library.parts.compose_plan): the torso stretched by its shape, every other part on
 *  its slot, stretched, the right legs mirrored, posed. */
export function kitPlan(kit: Kit, c: KitComposition): PlacedPart[] {
  if (isHeadOnly(kit)) { // a bust: the head alone, upright, in its own frame (compose_plan's head-only branch)
    const head = partOf(kit, 'head', c.variants.head) ?? partOf(kit, 'head', kit.defaults.head);
    const s = head?.stretch ?? [1, 1, 1];
    return head ? [{ slot: 'head', part: head, matrix: new THREE.Matrix4().makeScale(s[0], s[1], s[2]) }] : [];
  }
  const v = effectiveVariants(kit, c);
  const pose = kit.poses.find((p) => p.pose_id === c.pose_id) ?? kit.poses[0];
  const torso = partOf(kit, 'torso', v.torso)!;
  const preset = torso.presets?.find((p) => p.preset_id === c.preset_id) ?? torso.presets?.[0];
  const ts = preset?.stretch ?? torso.stretch ?? [1, 1, 1];
  const out: PlacedPart[] = [{ slot: 'torso', part: torso, matrix: new THREE.Matrix4().makeScale(ts[0], ts[1], ts[2]) }];
  for (const slot of SLOTS) {
    const part = partOf(kit, SLOT_KIND[slot], v[SLOT_KIND[slot]]);
    const att = torso.attachments?.[slot];
    if (!part?.joint || !att) continue;
    out.push({ slot, part, matrix: placement(part.joint, att, slot, pose, part.stretch, ts, preset?.sockets?.[slot]) });
  }
  return out;
}

/** The marking and pattern masks a kit's parts have, by name (the `_c` and eye/nose masks aside): what a customer can
 *  switch on. */
export function markingsOf(m: KitManifest, kit: Kit): string[] {
  const layouts = new Set(kit.parts.map((p) => p.uv_layout).filter(Boolean));
  const names = (m.masks ?? []).filter((x) => layouts.has(x.uv_layout)).map((x) => x.name);
  return [...new Set(names.filter((n) => !n.endsWith('_c') && n !== EYE && n !== NOSE))].sort();
}

const rgb = (hex: string): [number, number, number] => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as [number, number, number];

/** (mask name, colour) painted over colour A, in order (kit_figure.mask_layers): the breed's coat layers bottom up,
 *  then the pattern and other markings (own_<region> switches paint nothing, decision 197); a marking in colour B, or
 *  in its own colour when the texture's `colours` names it (decision 194); its `_c` mask in colour C. */
export function maskLayers(t: KitTexture, eye?: string, nose?: string): [string, [number, number, number]][] {
  const b = t.secondary ?? t.base;
  const c = t.tertiary ?? b;
  const out: [string, [number, number, number]][] = [];
  for (const name of paintOrder([t.pattern, ...(t.markings ?? [])])) {
    out.push([name, rgb((t.colours?.[name] ?? b).hex)], [`${name}_c`, rgb(c.hex)]);
  }
  if (eye) out.push([EYE, rgb(eye)]);
  if (nose) out.push([NOSE, rgb(nose)]);
  return out;
}
