// Types for index.js: a dog's side view from a few parameters (schema body-shape-1).
export type Point = [number, number];
export type Part = 'far' | 'body' | 'head' | 'ear' | 'dark';
export type TailKind = 'bob' | 'curled' | 'sickle' | 'plume' | 'sabre' | 'whip' | 'otter';
export type Group = 'trunk' | 'neck' | 'head' | 'fore' | 'hind' | 'tail';
export type Unit = 'H' | 'deg' | 'x' | '';
/** group, key, label, min, max, step, unit */
export type Param = [Group, string, string, number, number, number, Unit];

export interface Leg {
  u: number; v: number;
  upper: number; upper_w: number; lower: number; lower_w: number;
  pastern: number; pastern_w: number; pastern_angle: number; foot: number; stance: number;
}
export interface Shape {
  schema: 'body-shape-1';
  trunk: { length: number; depth: number; inflate: number; tuck: number; lean: number; round: number; chest: number };
  neck: { angle: number; length: number; thick: number };
  head: { size: number; tilt: number };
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
  };
  problems: Problem[];
  frame: Frame;
}
/** A point of the drawing that can be dragged, and the parameters it sets. */
export interface Handle {
  id: string;
  group: Group;
  label: string;
  params: [Group, string][];
  point: Point;
  head?: boolean;
}

export const SCHEMA: 'body-shape-1';
export const PARAMS: Param[];
export const GROUPS: Record<Group, string>;
export const TAILS: TailKind[];
export const HANDLES: Omit<Handle, 'point'>[];
export function build(shape: Shape, ctx?: Context | null): Built;
export function defaults(fit: Fit, ctx?: Context | null): Shape;
export function fitLeg(shape: Shape, which: 'fore' | 'hind', bend: number): Shape;
export function validate(shape: unknown): string[];
export function frame(trunk: Shape['trunk']): Frame;
export function pivotAt(frame: Frame, u: number, v: number): Point;
export function rot(p: Point, c: Point, angle: number): Point;
export function headScale(ctx: Context, size: number): number;
export function handles(built: Built): Handle[];
/** Solve the handle's parameters so it lands as near the target as their ranges allow; changes the shape in place. */
export function dragHandle(shape: Shape, ctx: Context | null, id: string, target: Point, iterations?: number): Shape;
