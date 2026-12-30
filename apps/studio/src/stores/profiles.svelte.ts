// Per-job GenAI choices: the profile ("Run on"), its pipeline (single view or multiview) and
// its quality switches, shared by the batch builder and the one-off figurine flow. The kiosk never chooses: its jobs
// use the server default. The credit estimate is the provider's API price per figurine, where it prices by credit.
import { StudioApi } from '@petpop/core';
import type { GenaiProfileInfo, GenaiProfiles } from '@petpop/core';

/** What a job runs on, as the server records it. */
export interface JobRun { genai_profile?: string | null; pipeline?: string | null; options?: Record<string, boolean> | null }

const byHand = (profile: string) => profile.endsWith('-manual'); // the operator runs the request, nothing is charged by itself

/** API credits per figurine on this pipeline with these switches; null when the profile does not price by credit. */
function price(p: GenaiProfileInfo | null, pipeline: string | null | undefined, options: Record<string, boolean>): number | null {
  const pipe = p?.pipelines.find((x) => (pipeline ? x.name === pipeline : x.default));
  if (!p || pipe?.credits == null) return null;
  return pipe.credits + p.options.reduce((sum, o) => sum + ((options[o.name] ?? o.default) ? (o.credits ?? 0) : 0), 0);
}

class Profiles {
  offered = $state<GenaiProfiles | null>(null);
  choice = $state<string | null>(null);
  pipeline = $state<string | null>(null);
  options = $state<Record<string, boolean>>({});

  current = $derived<GenaiProfileInfo | null>(this.offered?.items.find((p) => p.name === this.choice) ?? null);
  /** API credits per figurine for the current choices, or null when the profile does not price by credit. */
  estimate = $derived(this.pipeline ? price(this.current, this.pipeline, this.options) : null);

  private defaults(p: GenaiProfileInfo | null) {
    this.pipeline = p?.pipelines.find((x) => x.default)?.name ?? null;
    this.options = Object.fromEntries((p?.options ?? []).map((o) => [o.name, o.default]));
  }
  async load() {
    try {
      const o = await StudioApi.profiles();
      const keep = o.items.some((p) => p.name === this.choice && p.ready);
      this.offered = o;
      if (!keep) {
        this.choice = o.default;
        this.defaults(o.items.find((p) => p.name === o.default) ?? null);
      }
    } catch {
      /* the offline overlay handles a dropped API; jobs then use the server default */
    }
  }
  /** What a new job would run on: the current choices, loading them if they are not here yet. */
  async chosen(): Promise<JobRun> {
    if (!this.choice) await this.load();
    return { genai_profile: this.choice, pipeline: this.pipeline, options: { ...this.options } };
  }
  /** What one figurine on this run charges by itself: API credits, 0 for nothing, null when it cannot be told (its
   *  profile is no longer offered, or the list did not load), so the caller asks rather than spends. */
  async runCost(job: JobRun | null): Promise<number | null> {
    const name = job?.genai_profile;
    if (!job || !name) return null;
    if (name === 'mock' || byHand(name)) return 0;
    const find = () => this.offered?.items.find((p) => p.name === name) ?? null;
    if (!find()) await this.load();
    const p = find();
    if (!p) return null;
    // a pipeline the profile no longer has leaves the price unknown
    if (job.pipeline && !p.pipelines.some((x) => x.name === job.pipeline)) return null;
    return price(p, job.pipeline, job.options ?? {}) ?? 0;
  }
  choose(name: string) {
    this.choice = name;
    this.defaults(this.offered?.items.find((p) => p.name === name) ?? null);
  }
  choosePipeline(name: string) {
    this.pipeline = name;
  }
  toggle(option: string) {
    this.options = { ...this.options, [option]: !this.options[option] };
  }
}

const profiles = new Profiles();
export const useProfiles = () => profiles;
