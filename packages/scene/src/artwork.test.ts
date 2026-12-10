// The kiosk draws a head's artwork as the print does, byte for byte (decision 196): every artwork on two real heads'
// maps, at four sizes, against the hashes petpop_library.artwork wrote (scripts/make_artwork_parity.py).
import { createHash } from 'node:crypto';
import { readFileSync, readdirSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { artworkMask, type Artwork, type VectorMap } from './artwork';

const root = resolve(__dirname, '../../..');
const parity = JSON.parse(readFileSync(resolve(root, 'fixtures/artwork/parity.json'), 'utf8')) as { px: number; sizes: number[]; masks: Record<string, string> };
const arts = readdirSync(resolve(root, 'data/artwork')).filter((f) => f.endsWith('.json')).sort()
  .map((f) => JSON.parse(readFileSync(resolve(root, 'data/artwork', f), 'utf8')) as Artwork);
const map = (b: string) => JSON.parse(readFileSync(resolve(root, `fixtures/artwork/${b}.map.json`), 'utf8')) as VectorMap;

describe('artwork drawn from a vector map', () => {
  for (const b of ['beagle', 'shih_tzu']) {
    it(`gives the print's bytes on the ${b}`, () => {
      const vm = map(b);
      let n = 0;
      for (const art of arts) {
        for (const s of parity.sizes) {
          const want = parity.masks[`${b}/${art.name}/${s.toFixed(1)}`];
          if (!want) continue;
          const got = createHash('sha256').update(artworkMask(vm, art, parity.px, s)).digest('hex');
          expect(got, `${b}/${art.name}/${s}`).toBe(want);
          n++;
        }
      }
      expect(n).toBe(arts.length * parity.sizes.length);
    });
  }
});
