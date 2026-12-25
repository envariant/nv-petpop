/// <reference types="vite/client" />
interface ImportMetaEnv {
  readonly VITE_MOCK?: string;
  readonly VITE_MODE?: 'kiosk' | 'app';
  readonly VITE_MODE_LOCK?: 'kiosk' | 'app';
}
