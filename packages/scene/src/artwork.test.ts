// The kiosk draws a head's artwork as the print does, byte for byte (decision 196): every artwork on two real heads'
// maps, at four sizes, against the hashes petpop_library.artwork wrote (scripts/make_artwork_parity.py).
import { createHash } from 'node:crypto';
import { readFileSync, readdirSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { artworkMask, ownArtwork, paintOrder, type Artwork, type VectorMap } from './artwork';

const root = resolve(__dirname, '../../..');
interface Case { breed: string; name: string; size: number; on: string[] | null; sizes: Record<string, number>; sha256: string }
const parity = JSON.parse(readFileSync(resolve(root, 'fixtures/artwork/parity.json'), 'utf8')) as {
  px: number; sizes: number[]; masks: Record<string, string>; cases: Case[]; print: { breed: string; px: number; masks: Record<string, string> };
};
const HEADS = ['beagle', 'shih_tzu', 'australian_shepherd'];
const arts = readdirSync(resolve(root, 'data/artwork')).filter((f) => f.endsWith('.json')).sort()
  .map((f) => JSON.parse(readFileSync(resolve(root, 'data/artwork', f), 'utf8')) as Artwork);
const map = (b: string) => JSON.parse(readFileSync(resolve(root, `fixtures/artwork/${b}.map.json`), 'utf8')) as VectorMap;

describe('artwork drawn from a vector map', () => {
  for (const b of HEADS) {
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

  // decision 197: a breed's coat layers ride in its map, their region pieces switched and sized by the texture
  it("draws each breed's coat layers as the print does, switches on, off and sized", () => {
    const maps = new Map(HEADS.map((b) => [b, map(b)]));
    expect(new Set(parity.cases.map((c) => c.breed))).toEqual(new Set(HEADS));
    for (const c of parity.cases) {
      const vm = maps.get(c.breed)!;
      const got = createHash('sha256').update(artworkMask(vm, ownArtwork(vm, c.name)!, parity.px, c.size, c.on ?? undefined, c.sizes)).digest('hex');
      expect(got, JSON.stringify(c)).toBe(c.sha256);
    }
  });

  // decision 203: an artwork is drawn at its tile's size, the print's painted square among them
  it("draws at the print's size as the print does", () => {
    const vm = map(parity.print.breed);
    const all = [...arts, ...(vm.artworks ?? [])];
    for (const [name, want] of Object.entries(parity.print.masks)) {
      const art = all.find((a) => a.name === name)!;
      const got = createHash('sha256').update(artworkMask(vm, art, parity.print.px)).digest('hex');
      expect(got, name).toBe(want);
    }
    expect(Object.keys(parity.print.masks).length).toBeGreaterThan(arts.length);
  });

  it('paints the coat first and the switches not at all', () => {
    expect(paintOrder(['blaze', 'coat_c', null, 'own_ears', 'coat_b', 'blaze'])).toEqual(['coat_b', 'coat_c', 'blaze']);
  });
});
