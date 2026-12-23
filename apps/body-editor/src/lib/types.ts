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
