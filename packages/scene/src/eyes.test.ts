import * as THREE from 'three';
import { describe, expect, it } from 'vitest';
import { eyeMeshes, glossRoughness, irisPixels, PUPIL, COAT_ROUGHNESS, GLOSS_ROUGHNESS, type KitEyes } from './eyes';

describe('eyes on screen', () => {
  it('an iris is the eye colour with a black pupil at its centre, clear outside the disc', () => {
    const n = 64;
    const px = irisPixels('#3070C0', n);
    const at = (x: number, y: number) => Array.from(px.slice((y * n + x) * 4, (y * n + x) * 4 + 4));
    expect(at(32, 32).slice(0, 3)).toEqual([0, 0, 0]);
    const ring = at(32 + Math.round(((PUPIL + 1) / 2) * 32), 32);
    expect(ring).toEqual([0x30, 0x70, 0xc0, 255]);
    expect(at(0, 0)[3]).toBe(0);
  });

  it('each eye faces the way it looks, at its centre, an iris and a dome', () => {
    const eyes: KitEyes = { radius: 2, L: { centre: [5, 1, 6], axis: [0.6, 0, 0.8] }, R: { centre: [-5, 1, 6], axis: [-0.6, 0, 0.8] } };
    const root = eyeMeshes(eyes, '#3B2412');
    const left = root.getObjectByName('eye_L')!;
    expect(left.position.toArray()).toEqual([5, 1, 6]);
    const z = new THREE.Vector3(0, 0, 1).applyQuaternion(left.quaternion);
    expect(z.x).toBeCloseTo(0.6, 6);
    expect(z.z).toBeCloseTo(0.8, 6);
    expect(left.children.length).toBe(2);
    const dome = (left.children[1] as THREE.Mesh).geometry;
    dome.computeBoundingBox();
    expect(dome.boundingBox!.min.z).toBeCloseTo(0, 6); // a hemisphere: its rim on the iris, bulging forwards
    expect(dome.boundingBox!.max.z).toBeCloseTo(2, 6);
  });

  it('the nose is glossy and the coat matte in the roughness map', () => {
    const t = glossRoughness(new Float64Array([0, 1, 0, 0]), 2);
    const d = t.image.data as Uint8Array;
    expect(d[1]).toBe(Math.round(255 * COAT_ROUGHNESS));
    expect(d[3]).toBe(Math.round(255 * GLOSS_ROUGHNESS));
  });
});
