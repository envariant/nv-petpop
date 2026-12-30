// Studio curation state (BRIEF Section 16, M8): the batch spec builder, the review grid, the parts and pattern
// editors and releases. The single-figurine Generate flow keeps its own state in session.svelte.ts.
import { ApiFailure, StudioApi } from '@petpop/core';
import { useConfirm } from './confirm.svelte';
import { useProfiles } from './profiles.svelte';
import { firstRun } from './spend';
import type { Batch, BatchCreate, ItemKind, LibraryItem, LibraryItemPatch, ReleaseInfo, ReviewDecision, Species } from '@petpop/core';

/** Variants a batch can apply over each breed preset (PetSpec patches; every value is in the vocabulary). */
export const VARIANTS: { label: string; title: string; patch: Record<string, unknown> }[] = [
  { label: 'preset', title: 'Breed preset', patch: {} },
  { label: 'big_ears', title: 'Big ears', patch: { ears: { size: 'large' } } },
  { label: 'stocky', title: 'Stocky', patch: { body: { build: 'stocky' } } },
  { label: 'slim', title: 'Slim', patch: { body: { build: 'slim' } } },
  { label: 'long_tail', title: 'Long tail', patch: { tail: { length: 'long' } } },
  { label: 'short_muzzle', title: 'Short muzzle', patch: { head: { muzzle_length: 'short' } } },
];
export const MAX_FIGURINES = 60;

const message = (e: unknown) =>
  e instanceof ApiFailure ? (e.status === 403 ? 'Your role cannot do that.' : typeof e.detail === 'string' ? e.detail : JSON.stringify(e.detail)) : 'Something went wrong.';

class Curate {
  species = $state<Species>('dog');
  breeds = $state<string[]>([]);
  variants = $state<string[]>(['preset']);
  seeds = $state(1);
  batches = $state<Batch[]>([]);
  batch = $state<Batch | null>(null);
  kind = $state<ItemKind>('region');
  items = $state<LibraryItem[]>([]);
  selected = $state<LibraryItem | null>(null);
  /** The open item's unsaved edits (library/Editor.svelte keeps it); null when there are none. */
  draft = $state.raw<LibraryItemPatch | null>(null);
  releases = $state<ReleaseInfo[]>([]);
  busy = $state(false);
  error = $state<string | null>(null);
  notice = $state<string | null>(null);

  private async run<T>(f: () => Promise<T>): Promise<T | null> {
    this.busy = true;
    this.error = null;
    this.notice = null;
    try {
      return await f();
    } catch (e) {
      this.error = message(e);
      return null;
    } finally {
      this.busy = false;
    }
  }
  private replace(r: LibraryItem) {
    this.items = this.items.map((i) => (i.id === r.id ? r : i));
    if (this.selected?.id === r.id) this.selected = r;
  }

  /** Do something that closes the open item: at once, or with unsaved edits, once the curator says what becomes of them. */
  guard(action: () => unknown) {
    const draft = this.draft;
    if (!draft) return void action();
    useConfirm().ask({
      title: 'Save your changes?',
      body: `${this.selected?.name ?? 'This item'} has edits that are not saved yet.`,
      cancel: 'Keep editing',
      actions: [
        { label: 'Save', testId: 'confirm-save', run: async () => { if (await this.edit(draft)) action(); } },
        { label: 'Discard', testId: 'confirm-discard', run: action },
      ],
    });
  }
  setSpecies(s: Species) {
    this.species = s;
    this.breeds = [];
    this.items = [];
    this.selected = null;
  }
  toggleBreed(id: string) {
    this.breeds = this.breeds.includes(id) ? this.breeds.filter((b) => b !== id) : [...this.breeds, id];
  }
  toggleVariant(label: string) {
    const on = this.variants.includes(label) ? this.variants.filter((v) => v !== label) : [...this.variants, label];
    this.variants = on.length ? on : ['preset'];
  }
  async startBatch() {
    const on = await useProfiles().chosen();
    const body: BatchCreate = {
      species: this.species, breeds: [...this.breeds], seeds: this.seeds, first_seed: 1, ...on,
      variants: VARIANTS.filter((v) => this.variants.includes(v.label)).map((v) => ({ label: v.label, patch: v.patch })),
    };
    const figurines = body.breeds.length * body.variants!.length * this.seeds;
    const some = `${figurines} figurine${figurines === 1 ? '' : 's'}`;
    await firstRun(on, { title: `Generate ${some}?`, body: `This makes ${some}`, figurines }, () => this.createBatch(body));
  }
  private async createBatch(body: BatchCreate) {
    const b = await this.run(() => StudioApi.createBatch(body));
    if (b) {
      this.batch = b;
      this.breeds = [];
      this.notice = `Batch started: ${b.summary.figurines} figurines`;
    }
  }
  async loadBatches() {
    // polled every few seconds: silent, so it never clears the notice or error the curator is reading
    try {
      this.batches = (await StudioApi.batches()).items;
    } catch {
      /* the offline overlay handles a dropped API */
    }
  }
  async openBatch(id: string) {
    const b = await this.run(() => StudioApi.batch(id));
    if (b) this.batch = b;
  }
  async refreshBatch() {
    const id = this.batch?.batch_id;
    if (!id) return;
    try {
      const b = await StudioApi.batch(id);
      if (this.batch?.batch_id === id) this.batch = b; // unless another batch was opened meanwhile
    } catch {
      /* the offline overlay handles a dropped API */
    }
  }
  async decide(decisions: ReviewDecision[]) {
    if (!this.batch) return;
    const id = this.batch.batch_id;
    const r = await this.run(() => StudioApi.review(id, decisions));
    if (r && this.batch?.batch_id === id) this.batch = r;
  }
  async loadItems(k?: ItemKind) {
    const want = k ?? this.kind;
    const r = await this.run(() => StudioApi.libraryItems(this.species, want));
    if (r) {
      this.items = r.items;
      this.kind = want;
      this.selected = r.items.find((i) => i.id === this.selected?.id) ?? null;
    }
  }
  /** Whether it was saved. */
  async edit(patch: LibraryItemPatch): Promise<boolean> {
    const it = this.selected;
    if (!it) return false;
    const r = await this.run(() => StudioApi.editItem(it.species, it.kind, it.id, patch));
    if (r) {
      this.replace(r);
      this.selected = r;
      this.notice = `Saved ${r.name} as version ${r.version}`;
    }
    return !!r;
  }
  async publish(item: Pick<LibraryItem, 'species' | 'kind' | 'id'>) {
    const r = await this.run(() => StudioApi.publishItem(item.species, item.kind, item.id));
    if (r) {
      this.replace(r);
      this.notice = `Published ${r.name} v${r.version}`;
    }
  }
  async unpublish(item: LibraryItem) {
    const r = await this.run(() => StudioApi.unpublishItem(item.species, item.kind, item.id));
    if (r) this.replace(r);
  }
  async loadReleases() {
    const r = await this.run(() => StudioApi.releases());
    if (r) this.releases = r.items;
  }
  async release() {
    const r = await this.run(() => StudioApi.createRelease(this.species));
    if (r) {
      await this.loadReleases();
      this.notice = `${r.release_version} is out: the kiosk loads it within 30 s`;
    }
  }
}

const curate = new Curate();
export const useCurate = () => curate;
