// Per-job GenAI choices: the profile ("Run on"), its pipeline (single view or multiview) and
// its quality switches, shared by the batch builder and the one-off figurine flow. The kiosk never chooses: its jobs
// use the server default. The credit estimate is the provider's API price per figurine, where it prices by credit.
import { StudioApi } from '@petpop/core';
import type { GenaiProfileInfo, GenaiProfiles } from '@petpop/core';

class Profiles {
  offered = $state<GenaiProfiles | null>(null);
  choice = $state<string | null>(null);
  pipeline = $state<string | null>(null);
  options = $state<Record<string, boolean>>({});

  current = $derived<GenaiProfileInfo | null>(this.offered?.items.find((p) => p.name === this.choice) ?? null);
  /** API credits per figurine for the current choices, or null when the profile does not price by credit. */
  estimate = $derived.by<number | null>(() => {
    const p = this.current;
    const pipe = p?.pipelines.find((x) => x.name === this.pipeline);
    if (!p || pipe?.credits == null) return null;
    return pipe.credits + p.options.reduce((sum, o) => sum + (this.options[o.name] ? (o.credits ?? 0) : 0), 0);
  });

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
