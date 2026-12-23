// Types for index.js: a dog's side view from a few parameters (schema body-shape-4).
export type Point = [number, number];
export type Part = 'far' | 'body' | 'head' | 'ear' | 'dark';
export type TailKind = 'bob' | 'curled' | 'sickle' | 'plume' | 'sabre' | 'whip' | 'otter';
export type Group = 'size' | 'trunk' | 'neck' | 'head' | 'fore' | 'hind' | 'tail';
export type Unit = 'H' | 'deg' | 'x' | 'cm' | '';
/** group, key, label, min, max, step, unit */
export type Param = [Group, string, string, number, number, number, Unit];

export interface Leg {
  u: number; v: number;
  upper: number; upper_w: number; lower: number; lower_w: number;
  pastern: number; pastern_w: number; pastern_angle: number; foot: number; stance: number;
}
export interface Shape {
  schema: 'body-shape-4';
  /** the height at the withers in cm: the whole dog scales with it */
  size: { height: number };
  trunk: { length: number; depth: number; inflate: number; tuck: number; lean: number; round: number; chest: number };
  neck: { angle: number; length: number; thick: number };
  /** pivot_x, pivot_y: the point of the head the neck reaches and the head tilts about, from the back of the skull (0)
   * to the nose (1), and below (-) or above the eye in head depths */
  head: { size: number; tilt: number; pivot_x: number; pivot_y: number };
  fore: Leg;
  hind: Leg;
  tail: { kind: TailKind; angle: number; length: number; width: number };
}
/** A head profile (data/breeds/dog_head_profiles.json): the mesh seen from the side. */
export interface HeadProfile {
  outline: Point[]; ears: Point[][]; nose: Point[][];
  eye: { centre: Point; radius: number };
  nose_tip: Point; length: number; width: number; depth: number; back: number;
}
export interface Context { head: HeadProfile; headLengthCm: number; headSeen: number; heightCm: number }
/** A breed's fitted proportions (data/breeds/dog_body_proportions.json). */
export type Fit = Record<string, unknown> & {
  height_cm: number; body_length: number; torso: string; build: string; legs: string;
  withers: number; brisket: number; loin: number; croup: number; leg_width: number; hind_angulation: number;
  nose: Point; tail: { kind: TailKind; angle: number; length: number; thickness: number };
};
export interface Problem { leg: 'fore' | 'hind'; short: number; text: string }
export interface Frame { L: number; D: number; W: Point; top(x: number): number; bottom(x: number): number }
export interface Built {
  parts: [Part, Point[]][];
  pivots: { fore: Point; hind: Point };
  /** pivot, elbow or stifle, wrist or hock, foot */
  joints: { fore: [Point, Point, Point, Point]; hind: [Point, Point, Point, Point] };
  nape: Point;
  withers: Point;
  /** points the handles sit on: the trunk's corners, the nape and throat, the nose (with a head), the tail's tip, toes */
  anchors: Record<'rump' | 'underRump' | 'loin' | 'brisket' | 'chest' | 'nape' | 'throat' | 'tailTip' | 'foreToe' | 'hindToe', Point> & {
    nose: Point | null;
    /** the eye's centre (with a head): the handle that swings the head about the withers */
    eye: Point | null;
  };
  /** where each width (and the roundness, wedge to oblong, and the tail's kind) can be pulled, and the direction */
  grips: Record<string, { point: Point; axis: Point; centre?: Point }>;
  /** each leg's sections (near and far), the tail and the trunk, for finding what a point is on and for pictures */
  regions: { fore: Point[][]; hind: Point[][]; tail: Point[][]; trunk: Point[][] };
  problems: Problem[];
  frame: Frame;
}
/** A point of the drawing that can be dragged, and the parameters it sets. */
export interface Handle {
  id: string;
  group: Group;
  label: string;
  params: [Group, string][];
  /** where the handle is drawn */
  point: Point;
  /** the point a drag moves: the same as `point`, but a width's edge for a width grip drawn on the centre line */
  anchor: Point;
  /** a grip moves along this unit vector only, drawn as a two-headed arrow */
  axis?: Point;
  /** drawn as a small picture of its value instead of an arrow */
  glyph?: 'inflate';
  head?: boolean;
  /** the head's pivot, drawn on the neck's apex: dragging it slides the head over the apex (the neck unchanged), so
   * the head follows the pointer and the point of the head on the apex is the new pivot */
  pivot?: boolean;
}

export const SCHEMA: 'body-shape-4';
export const PARAMS: Param[];
export const GROUPS: Record<Group, string>;
export const TAILS: TailKind[];
export const HANDLES: Omit<Handle, 'point' | 'anchor'>[];
export function build(shape: Shape, ctx?: Context | null): Built;
export function defaults(fit: Fit, ctx?: Context | null): Shape;
export function fitLeg(shape: Shape, which: 'fore' | 'hind', bend: number): Shape;
export function validate(shape: unknown): string[];
export function frame(trunk: Shape['trunk']): Frame;
export function pivotAt(frame: Frame, u: number, v: number): Point;
export function rot(p: Point, c: Point, angle: number): Point;
export function headScale(ctx: Context, size: number): number;
export function handles(built: Built): Handle[];
/** Where a handle can go within its parameters' ranges: one parameter, the path from its least to its greatest and
 * those ends; two, the outline of the reachable region and the two paths through the handle now. */
export function handleRange(shape: Shape, ctx: Context | null, id: string, n?: number): {
  outline: Point[] | null; paths: Point[][]; ends: [Point, Point] | null;
};
/** Solve the handle's parameters so it lands as near the target as their ranges allow; changes the shape in place. */
export function dragHandle(shape: Shape, ctx: Context | null, id: string, target: Point, iterations?: number): Shape;
/** A shape in the current schema: a body-shape-1 shape (no size) takes the breed's standard height; a 1 or 2 shape's
 * head takes the pivot that puts it where it sat; a 3 shape's pivot moves to the neck's new point. */
export function upgrade<T>(shape: T, heightCm: number): T extends { schema: 'body-shape-1' | 'body-shape-2' | 'body-shape-3' } ? Shape : T;
/** Where the body meets the legs, in H: the brisket and the loin. */
export function levels(built: Built): { brisket: number; loin: number };
/** The brisket or loin moved to height y (in H) by the depth or the tuck-up, both legs refitted to the ground. */
export function setLevel(shape: Shape, ctx: Context | null, which: 'brisket' | 'loin', y: number): Shape;
