import type { Context, Fit, Shape } from '@petpop/body-shape';

/** One breed as /api/breeds sends it. */
export interface Breed {
  id: string;
  n: number;
  label: string;
  height_cm: number;
  weight_kg: number;
  head_scale: number;
  /** true when its proportions were measured from a side-view photo, false when taken from similar breeds */
  measured: boolean;
  fit: Fit;
  ctx: Context;
}

export interface BreedData {
  species: string;
  breeds: Breed[];
  smallest: string;
  largest: string;
}

export type Verdict = 'right' | 'fix';

export interface Version {
  version: number;
  verdict: Verdict;
  notes: string;
  user: string;
  created_at: string;
  shape: Shape;
  pose?: Record<string, unknown>;
}

export interface Draft {
  shape: Shape | null;
  notes: string;
  user: string;
  saved_at: string;
}

/** A breed's line of versions, oldest first, and the edits not yet recorded. */
export interface Entry {
  versions: Version[];
  draft?: Draft;
}

export type Filter = 'all' | 'todo' | 'right' | 'fix';

/** A breed's side-view photograph, cut out and turned to face right, placed in cm the way the traced outlines are:
 * the ground at y = 0 and the back at back_cm at the withers (scripts/breeds/reference_library.py). */
export interface Reference {
  id: string;
  image: string;
  px: [number, number];
  flipped: boolean;
  /** the cut-out's box in cm: x from the dog's rear-most point, y up from the ground */
  box: { x: number; y: number; w: number; h: number };
  /** the x of the dog's front-most point (the nose, as a rule), in cm */
  front: number;
  back_cm: number;
  /** the photograph the side-view pick chose for the breed's outline */
  picked: boolean;
  score: number | null;
  source: { file: string; page: string; author: string; licence: string };
}
