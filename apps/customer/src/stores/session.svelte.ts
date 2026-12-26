// One visitor's session (runes). reset() wipes everything (idle, Start over, Done). The customer app talks only to
// the /kiosk routes and never depends on the GenAI host (BRIEF Section 17). The design itself is stores/design.svelte.ts.
import { ApiFailure, KioskApi, randomSeed, specFromBreed } from '@petpop/core';
import type { BespokeAccepted, Breed, CompositionBody, PaymentOffer, PetSpec, Species } from '@petpop/core';
import { useDesign } from './design.svelte';
import { useAccount } from './account.svelte';
import { isKiosk } from '@petpop/ui-svelte';

/** Something the customer would lose, asked before it goes (screens/Ask.svelte). */
export interface Question { title: string; body: string; yes: string; no: string; run: () => unknown }

/** One step back from each screen; the order has none (it is placed), and the account goes back where it was opened. */
const BACK: Partial<Record<Screen, Screen>> = { breed: 'species', design: 'breed', name: 'design', bespoke: 'design', contact: 'name' };

export type Screen = 'attract' | 'species' | 'breed' | 'design' | 'name' | 'contact' | 'order' | 'bespoke' | 'account';

// Actions are arrow functions, so a screen can hand one on as a callback.
class SessionStore {
  screen = $state<Screen>('attract');
  sessionId = $state<string | null>(null);
  idleSeconds = $state(90);
  countdownSeconds = $state(15);
  bespokeEnabled = $state(false);
  payment = $state<PaymentOffer | null>(null); // how this server takes payment; null: at the counter
  species = $state<Species | null>(null);
  breed = $state<Breed | null>(null);
  spec = $state<PetSpec | null>(null);
  bespoke = $state<BespokeAccepted | null>(null);
  error = $state<string | null>(null);
  question = $state.raw<Question | null>(null);
  /** The screen the account was opened from, with a figurine or an order in progress: the way back to it. */
  returnTo = $state<Screen | null>(null);

  go = (s: Screen) => {
    this.screen = s;
    this.error = null;
  };
  /** One step back, keeping the design. From the first step or an order that is under way it starts over instead. */
  back = () => {
    if (this.screen === 'account') return this.leaveAccount();
    const to = this.bespoke ? undefined : BACK[this.screen];
    if (to) this.go(to);
    else this.startOver();
  };
  /** Wipe the session: at once when there is nothing to lose, else once the customer says so. */
  startOver = () => {
    const d = useDesign();
    const o = d.order;
    const placed = !!o && (!this.payment || o.payment?.status === 'paid'); // it goes ahead without this screen
    if (!d.active || placed || this.bespoke) return this.reset();
    this.question = {
      title: 'Start over?', yes: 'Start over', no: o ? 'Keep my order' : 'Keep my figurine', run: this.reset,
      body: o ? 'Your order is not paid yet, so it will not be made.' : `Your ${this.breed?.short_label ?? 'figurine'} and everything you changed on it will be gone.`,
    };
  };
  openAccount = () => {
    if (this.screen !== 'account') this.returnTo = this.screen === 'attract' ? null : this.screen;
    this.go('account');
  };
  leaveAccount = () => {
    this.go(this.returnTo ?? 'attract');
    this.returnTo = null;
  };
  private clear() {
    this.returnTo = null;
    this.question = null;
    this.sessionId = null;
    this.species = null;
    this.breed = null;
    this.spec = null;
    this.bespoke = null;
    this.error = null;
  }
  start = async () => {
    this.clear();
    this.screen = 'species';
    try {
      const s = await KioskApi.createSession();
      this.sessionId = s.session_id;
      this.idleSeconds = s.idle_policy.idle_seconds;
      this.countdownSeconds = s.idle_policy.countdown_seconds;
      this.bespokeEnabled = s.bespoke_enabled;
      this.payment = s.payment ?? null;
    } catch {
      /* the offline overlay retries */
    }
  };
  chooseSpecies = (s: Species) => {
    this.species = s;
    this.breed = null;
    this.spec = null;
    this.screen = 'breed';
  };
  chooseBreed = (b: Breed) => {
    this.breed = b;
    this.spec = specFromBreed(this.species!, b, randomSeed());
    this.screen = 'design';
  };
  requestBespoke = async (contact: string) => {
    const composition = useDesign().composition;
    if (!this.sessionId || !composition) return;
    this.error = null;
    try {
      // The design goes to the studio as the bespoke job's starting point (BRIEF Section 17).
      const created = await KioskApi.createComposition(this.sessionId, composition as CompositionBody);
      this.bespoke = await KioskApi.bespoke(created.composition_id, contact.trim() || undefined);
    } catch (e) {
      this.error = e instanceof ApiFailure && e.status === 409 ? String(e.detail) : 'Something went wrong. Please ask a member of staff.';
    }
  };
  reset = () => {
    useDesign().reset();
    if (isKiosk) void useAccount().signOut(); // a kiosk forgets the customer with the session
    this.clear();
    this.screen = 'attract';
  };
}

const session = new SessionStore();
export const useSession = () => session;
