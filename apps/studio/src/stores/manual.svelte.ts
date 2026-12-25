// Manual mode: provider requests the operator runs in the vendor's own app (Tripo Studio). The inbox
// lists them; uploading an output resumes its job.
import { ApiFailure, StudioApi } from '@petpop/core';
import type { ManualTask } from '@petpop/core';

export type ManualFilter = 'pending' | 'submitted' | 'all';

const message = (e: unknown) =>
  e instanceof ApiFailure ? (typeof e.detail === 'string' ? e.detail : JSON.stringify(e.detail)) : 'Something went wrong.';

class Manual {
  tasks = $state<ManualTask[]>([]);
  pending = $state(0);
  filter = $state<ManualFilter>('pending');
  selectedId = $state<string | null>(null);
  busy = $state(false);
  error = $state<string | null>(null);
  notice = $state<string | null>(null);

  async load() {
    try {
      const r = await StudioApi.manualTasks(this.filter);
      const keep = r.items.some((t) => t.task_id === this.selectedId);
      this.tasks = r.items;
      this.pending = r.pending;
      if (!keep) this.selectedId = r.items[0]?.task_id ?? null;
    } catch {
      /* the offline overlay handles a dropped API */
    }
  }
  select(id: string | null) {
    this.selectedId = id;
    this.error = null;
    this.notice = null;
  }
  async submit(file: File, slot?: string): Promise<ManualTask | null> {
    const id = this.selectedId;
    if (!id) return null;
    this.busy = true;
    this.error = null;
    this.notice = null;
    try {
      const t = await StudioApi.submitManual(id, file, file.name, slot);
      const left = (t.expects.slots ?? []).filter((x) => !(t.filled ?? []).includes(x));
      this.notice = left.length ? `${slot} view received; still to come: ${left.join(', ')}.` : `${t.title}: ${file.name} received, the job carries on.`;
      await this.load();
      return t;
    } catch (e) {
      this.error = message(e);
      return null;
    } finally {
      this.busy = false;
    }
  }
}

const manual = new Manual();
export const useManual = () => manual;
