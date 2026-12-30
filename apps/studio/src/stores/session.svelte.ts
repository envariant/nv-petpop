// Studio state (runes): the signed-in staff user and the one-off figurine flow (species to result).
import { useProfiles } from './profiles.svelte';
import type { JobRun } from './profiles.svelte';
import { firstRun } from './spend';
import { ApiFailure, StudioApi, applyPatch, clone, randomSeed, setPath, setStaffToken, specFromBreed } from '@petpop/core';
import type { Breed, Job, ParseResponse, PetSpec, ProgressEvent, Species, StaffUser } from '@petpop/core';

// The Generate workspace (batch builder), Review, Library and Releases (M8), Manual, and the one-off figurine flow.
export type Screen = 'generate' | 'review' | 'library' | 'releases' | 'manual' | 'parts' | 'rigging' | 'species' | 'breed' | 'build' | 'brief' | 'name' | 'generating' | 'result';
const TOKEN_KEY = 'pp-studio-token';
const JOB_KEY = 'pp-studio-job'; // the open one-off figurine, so a reload keeps the way back to it

export type Previews = Record<string, string>;

function remember(token: string | null): void {
  setStaffToken(token);
  try {
    if (token) sessionStorage.setItem(TOKEN_KEY, token);
    else sessionStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage may be blocked; the login lasts until reload */
  }
}

function rememberJob(id: string | null): void {
  try {
    if (id) sessionStorage.setItem(JOB_KEY, id);
    else sessionStorage.removeItem(JOB_KEY);
  } catch {
    /* storage may be blocked; the queue still opens it */
  }
}

/** Tweak sends the user-editable part of the spec; the server keeps the seed. */
export function tweakPatch(spec: PetSpec): Record<string, unknown> {
  const { seed: _seed, spec_version: _v, species: _s, ...rest } = spec as unknown as Record<string, unknown>;
  void _seed; void _v; void _s;
  return rest;
}

class Session {
  user = $state<StaffUser | null>(null);
  loginError = $state<string | null>(null);
  screen = $state<Screen>('species');
  species = $state<Species | null>(null);
  breed = $state<Breed | null>(null);
  spec = $state<PetSpec | null>(null);
  tapped = $state<string[]>([]);
  briefText = $state('');
  parse = $state<ParseResponse | null>(null);
  highlights = $state<string[]>([]);
  jobId = $state<string | null>(null);
  job = $state<Job | null>(null);
  events = $state<ProgressEvent[]>([]);
  previews = $state<Previews>({});
  ticket = $state<string | null>(null);
  tweakOf = $state<string | null>(null);
  error = $state<string | null>(null);

  /** Back to an empty figure, on the given screen. */
  clearFigure(to: Screen = 'species') {
    this.screen = to;
    this.species = null;
    this.breed = null;
    this.spec = null;
    this.tapped = [];
    this.briefText = '';
    this.parse = null;
    this.highlights = [];
    this.jobId = null;
    rememberJob(null);
    this.job = null;
    this.events = [];
    this.previews = {};
    this.ticket = null;
    this.tweakOf = null;
    this.error = null;
  }

  async login(username: string, password: string) {
    try {
      const t = await StudioApi.login(username, password);
      remember(t.token);
      this.clearFigure('generate');
      this.user = t.user;
      this.loginError = null;
    } catch (e) {
      this.loginError = e instanceof ApiFailure && e.status === 401 ? 'Wrong username or password.' : 'Could not reach the studio.';
    }
  }
  async restore() {
    let token: string | null = null;
    try {
      token = sessionStorage.getItem(TOKEN_KEY);
    } catch {
      token = null;
    }
    if (!token) return;
    setStaffToken(token);
    try {
      this.user = await StudioApi.me();
      this.screen = 'generate';
    } catch {
      remember(null);
      return;
    }
    let open: string | null = null;
    try {
      open = sessionStorage.getItem(JOB_KEY);
    } catch {
      open = null;
    }
    if (open) await this.loadJob(open);
  }
  logout() {
    remember(null);
    this.user = null;
    this.clearFigure();
  }
  go(s: Screen) {
    this.screen = s;
    this.error = null;
  }
  chooseSpecies(s: Species) {
    this.species = s;
    this.breed = null;
    this.spec = null;
    this.tapped = [];
    this.screen = 'breed';
  }
  chooseBreed(b: Breed) {
    const seed = this.spec?.seed ?? randomSeed();
    const name = (this.spec as { pet_name?: string } | null)?.pet_name;
    this.breed = b;
    this.spec = specFromBreed(this.species!, b, seed, name);
    this.tapped = [];
    this.highlights = [];
    this.parse = null;
    this.screen = 'build';
  }
  tap(path: string, value: unknown) {
    if (!this.spec) return;
    const next = clone(this.spec) as unknown as Record<string, unknown>;
    setPath(next, path, value);
    this.spec = next as unknown as PetSpec;
    if (!this.tapped.includes(path)) this.tapped = [...this.tapped, path];
    this.highlights = [];
  }
  setBrief(t: string) {
    this.briefText = t;
  }
  applyParse(r: ParseResponse) {
    if (!this.spec) return;
    const { spec: next, changed } = applyPatch(clone(this.spec), r.patch, this.tapped);
    (next as unknown as Record<string, unknown>).free_text = this.briefText.slice(0, 500);
    this.spec = next;
    this.parse = r;
    this.highlights = changed;
  }
  setName(n: string) {
    if (this.spec) this.spec = { ...this.spec, pet_name: n.slice(0, 24) } as PetSpec;
  }
  /** Make the figure: a new job on the chosen profile, or a tweak, which the server runs where the original ran. */
  async generate() {
    if (!this.spec) return;
    this.error = null;
    const spec = clone(this.spec);
    const of = this.tweakOf;
    const on = of ? (this.job?.job_id === of ? this.job : null) : await useProfiles().chosen();
    const name = (spec as { pet_name?: string }).pet_name ?? 'this figurine';
    await firstRun(on, of
      ? { title: `Make the tweaked ${name}?`, body: 'This makes a new figurine with your changes' }
      : { title: `Make ${name}?`, body: 'This makes one figurine' }, () => this.create(spec, of, on));
  }
  private async create(spec: PetSpec, of: string | null, on: JobRun | null) {
    try {
      const created = of ? await StudioApi.tweak(of, tweakPatch(spec)) : await StudioApi.createJob(spec, on?.genai_profile, on?.pipeline, on?.options);
      this.follow(created.job_id);
    } catch (e) {
      this.error = e instanceof ApiFailure && (e.status === 409 || e.status === 422) ? String(e.detail) : 'Something went wrong. Please try again.';
    }
  }
  /** A new job is under way: watch it. */
  private follow(id: string) {
    this.jobId = id;
    rememberJob(id);
    this.job = null;
    this.events = [];
    this.previews = {};
    this.ticket = null;
    this.tweakOf = null;
    this.screen = 'generating';
  }
  /** The open figurine failed: run it again from the start, as a new job. */
  async retry() {
    if (!this.jobId) return;
    this.error = null;
    try {
      this.follow((await StudioApi.retry(this.jobId)).job_id);
    } catch {
      this.error = 'Could not run it again. Please try once more.';
    }
  }
  /** Make a one-off figurine the open one. Whether it could be loaded. */
  private async loadJob(id: string): Promise<boolean> {
    try {
      const j = await StudioApi.job(id);
      this.clearFigure(this.screen);
      this.jobId = id;
      rememberJob(id);
      this.job = j;
      this.spec = j.spec;
      this.species = j.species;
      this.previews = { ...j.previews };
      this.ticket = j.status === 'fulfilled' ? (j.ticket ?? null) : null;
      return true;
    } catch {
      return false;
    }
  }
  /** Back to a one-off figurine, running or finished: its progress or its result. */
  async openJob(id: string): Promise<boolean> {
    if (!(await this.loadJob(id))) return false;
    this.screen = this.job?.status === 'done' || this.job?.status === 'fulfilled' ? 'result' : 'generating';
    return true;
  }
  /** Arrow functions: they are handed to subscribeJob as callbacks. */
  onEvent = (e: ProgressEvent) => {
    this.events = [...this.events, e];
    if (e.preview_url && e.preview_kind) this.previews = { ...this.previews, [e.preview_kind]: e.preview_url };
  };
  onJob = (j: Job) => {
    this.job = j;
    this.previews = { ...this.previews, ...j.previews };
    if (j.status === 'fulfilled') this.ticket = j.ticket ?? this.ticket;
  };
  async fulfil() {
    if (!this.jobId) return;
    this.ticket = (await StudioApi.fulfil(this.jobId)).ticket;
  }
  tweak() {
    this.tweakOf = this.jobId;
    this.spec = this.job?.spec ?? this.spec;
    this.screen = 'build';
    this.highlights = [];
  }
}

const session = new Session();
export const useSession = () => session;
