// The customer's account: sign-in by email or phone code, or with Apple or Google; the profile, its
// orders and push. In the app the sign-in is remembered on the device; on a kiosk it lasts until the session ends.
import { AccountApi, ApiFailure, setAccountToken } from '@petpop/core';
import type { Account, AccountSession, AuthConfig, Channel, CodeSent, KioskOrder, Provider } from '@petpop/core';
import { isKiosk } from '@petpop/ui-svelte';
import { providerToken } from '../social';
import { registerPush, unregisterPush } from '../push';

const KEY = 'pp-account';

export function failure(e: unknown, fallback = 'Something went wrong. Please try again.'): string {
  return e instanceof ApiFailure && typeof e.detail === 'string' ? e.detail : fallback;
}

function remember(token: string | null) {
  setAccountToken(token);
  if (isKiosk) return; // a kiosk never keeps a customer signed in
  try {
    if (token) localStorage.setItem(KEY, token);
    else localStorage.removeItem(KEY);
  } catch {
    /* storage may be blocked: the sign-in lasts until the app closes */
  }
}

// Actions are arrow functions, so a screen can hand one on as a callback.
class AccountStore {
  config = $state<AuthConfig | null>(null);
  account = $state<Account | null>(null);
  orders = $state<KioskOrder[]>([]);
  busy = $state(false);
  error = $state<string | null>(null);
  notice = $state<string | null>(null);

  private run = async <T>(f: () => Promise<T>, fallback?: string): Promise<T | null> => {
    this.busy = true;
    this.error = null;
    this.notice = null;
    try {
      return await f();
    } catch (e) {
      this.error = failure(e, fallback);
      return null;
    } finally {
      this.busy = false;
    }
  };

  load = async () => {
    try {
      this.config = await AccountApi.config();
    } catch {
      /* the offline overlay handles a dropped API */
    }
    if (isKiosk) return;
    let token: string | null = null;
    try {
      token = localStorage.getItem(KEY);
    } catch {
      token = null;
    }
    if (!token) return;
    setAccountToken(token);
    try {
      this.account = await AccountApi.me();
      void registerPush();
    } catch {
      remember(null);
    }
  };

  private signedIn(s: AccountSession) {
    remember(s.token);
    this.account = s.account;
    this.notice = s.linked ? `Signed in: your ${s.linked === 'apple' ? 'Apple' : 'Google'} sign-in is now linked to this account.` : null;
    void registerPush();
  }

  sendCode = (channel: Channel, to: string): Promise<CodeSent | null> =>
    this.run(() => AccountApi.sendCode(channel, to), 'We could not send a code.');

  verify = async (channel: Channel, to: string, code: string, name?: string) => {
    const s = await this.run(() => AccountApi.verify(channel, to, code, name));
    if (s) this.signedIn(s);
    return !!s;
  };

  withProvider = async (provider: Provider) => {
    const s = await this.run(async () => {
      const t = await providerToken(provider, this.config);
      return AccountApi.provider(provider, t.idToken, t.nonce, t.name);
    }, `Sign in with ${provider === 'apple' ? 'Apple' : 'Google'} did not finish.`);
    if (s) this.signedIn(s);
    return !!s;
  };

  rename = async (name: string) => {
    const a = await this.run(() => AccountApi.rename(name));
    if (a) this.account = a;
  };
  addContact = async (channel: Channel, to: string, code: string) => {
    const a = await this.run(() => AccountApi.addContact(channel, to, code));
    if (a) this.account = a;
    return !!a;
  };
  removeContact = async (channel: Channel) => {
    const a = await this.run(() => AccountApi.removeContact(channel));
    if (a) this.account = a;
  };
  link = async (provider: Provider) => {
    const a = await this.run(async () => {
      const t = await providerToken(provider, this.config);
      return AccountApi.link(provider, t.idToken, t.nonce);
    }, `Linking ${provider === 'apple' ? 'Apple' : 'Google'} did not finish.`);
    if (a) this.account = a;
  };
  unlink = async (provider: Provider) => {
    const a = await this.run(() => AccountApi.unlink(provider));
    if (a) this.account = a;
  };
  loadOrders = async () => {
    const r = await this.run(() => AccountApi.orders());
    if (r) this.orders = r.items;
  };
  signOut = async () => {
    await unregisterPush();
    try {
      await AccountApi.signOut();
    } catch {
      /* signed out here either way */
    }
    remember(null);
    this.account = null;
    this.orders = [];
  };
  remove = async () => {
    const ok = await this.run(async () => {
      await unregisterPush();
      await AccountApi.remove();
      return true;
    }, 'We could not delete the account.');
    if (ok) {
      remember(null);
      this.account = null;
      this.orders = [];
      this.notice = 'Your account is deleted.';
    }
  };
}

const account = new AccountStore();
export const useAccount = () => account;
