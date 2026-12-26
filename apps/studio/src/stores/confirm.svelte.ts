// One question at a time before something that cannot be taken back (runes): publishing a release, spending credits,
// losing unsaved edits. components/Confirm.svelte shows it; Cancel is always offered and changes nothing.
export interface ConfirmAction { label: string; testId: string; run: () => unknown }
export interface Question { title: string; body: string; actions: ConfirmAction[]; cancel?: string }

class ConfirmStore {
  question = $state.raw<Question | null>(null);

  ask(q: Question) {
    this.question = q;
  }
  cancel = () => (this.question = null);
  choose(a: ConfirmAction) {
    this.question = null;
    void a.run();
  }
}

const confirm = new ConfirmStore();
export const useConfirm = () => confirm;
