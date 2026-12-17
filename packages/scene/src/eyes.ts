// A head's eyes and its glossy nose on screen, as the thumbnail draws them (petpop_library/thumbnails.py): each eye a
// flat iris, a disc in the eye's colour with a black pupil at its centre, in the plane of the eye's circle, under a
// clear glossy hemisphere of the circle's radius that bulges the way the eye looks; the nose a near mirror where the
// coat is matte (a roughness map from the nose's mask). The print paints the eye and nose masks as before: these
// are what the screen and the thumbnail show, not what is printed.
import * as THREE from 'three';
import type { Vec3 } from './parts';

/** A head's eyes in its own frame (part_kit.schema.json `eyes`): a circle each, the pet's left (L) and right (R). */
export interface KitEyes { radius: number; L: { centre: Vec3; axis: Vec3 }; R: { centre: Vec3; axis: Vec3 } }

export const PUPIL = 0.5; // the pupil's radius, of the iris's (thumbnails.PUPIL)
export const COAT_ROUGHNESS = 0.75;
export const GLOSS_ROUGHNESS = 0.06;
const SEGMENTS = 48;
const IRIS_PX = 128;

const hexRgb = (h: string): [number, number, number] => {
  const s = h.replace('#', '');
  return [0, 2, 4].map((i) => parseInt(s.slice(i, i + 2), 16)) as [number, number, number];
};

/** The iris, `size` square RGBA, row 0 at the top: the eye's colour, a black pupil of PUPIL radii at its centre, each
 *  edge a pixel and a half wide; outside the disc transparent. */
export function irisPixels(colour: string, size = IRIS_PX, pupil = PUPIL): Uint8Array<ArrayBuffer> {
  const [r, g, b] = hexRgb(colour);
  const out = new Uint8Array(size * size * 4);
  const edge = 1.5 / (size / 2);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const dx = (x + 0.5) / (size / 2) - 1, dy = (y + 0.5) / (size / 2) - 1;
      const rho = Math.hypot(dx, dy);
      const dark = Math.min(1, Math.max(0, (pupil + edge / 2 - rho) / edge));
      const inside = Math.min(1, Math.max(0, (1 + edge / 2 - rho) / edge));
      const i = (y * size + x) * 4;
      out[i] = Math.round(r * (1 - dark));
      out[i + 1] = Math.round(g * (1 - dark));
      out[i + 2] = Math.round(b * (1 - dark));
      out[i + 3] = Math.round(255 * inside);
    }
  }
  return out;
}

/** The roughness map of a part whose nose covers `gloss` (size x size, 0 to 1, rows top down as its tile): matte
 *  where the coat is, near mirror where the nose is. The material's roughness is 1, the map's green channel says. */
export function glossRoughness(gloss: Float64Array, size: number): THREE.DataTexture {
  const data = new Uint8Array(size * size * 2);
  for (let i = 0; i < size * size; i++) {
    data[i * 2 + 1] = Math.round(255 * (COAT_ROUGHNESS + (GLOSS_ROUGHNESS - COAT_ROUGHNESS) * gloss[i]));
  }
  const tex = new THREE.DataTexture(data, size, size, THREE.RGFormat);
  tex.flipY = false; // as the albedo tile: v = 0 is the image's top row
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.generateMipmaps = true;
  tex.needsUpdate = true;
  return tex;
}

const Z = new THREE.Vector3(0, 0, 1);

/** The eyes of a head as meshes in its own frame (add them to the head's mesh): per eye a group at the circle's
 *  centre whose +Z is the way the eye looks, holding the iris (a disc) and the dome (a hemisphere over it). */
export function eyeMeshes(eyes: KitEyes, colour: string): THREE.Group {
  const root = new THREE.Group();
  root.name = 'eyes';
  const tex = new THREE.DataTexture(irisPixels(colour), IRIS_PX, IRIS_PX, THREE.RGBAFormat);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.generateMipmaps = true;
  tex.needsUpdate = true;
  const iris = new THREE.MeshStandardMaterial({ map: tex, roughness: 0.6, metalness: 0, alphaTest: 0.5, side: THREE.DoubleSide });
  const glass = new THREE.MeshPhysicalMaterial({ color: '#ffffff', metalness: 0, roughness: 0.03, transmission: 1, thickness: 0,
    ior: 1.4, specularIntensity: 1, clearcoat: 1, clearcoatRoughness: 0.02 });
  const disc = new THREE.CircleGeometry(eyes.radius, SEGMENTS);
  const dome = new THREE.SphereGeometry(eyes.radius, SEGMENTS, 12, 0, Math.PI * 2, 0, Math.PI / 2).rotateX(Math.PI / 2); // its pole +Z
  for (const side of ['L', 'R'] as const) {
    const e = eyes[side];
    const g = new THREE.Group();
    g.name = `eye_${side}`;
    g.position.set(e.centre[0], e.centre[1], e.centre[2]);
    g.quaternion.setFromUnitVectors(Z, new THREE.Vector3(e.axis[0], e.axis[1], e.axis[2]).normalize());
    g.add(new THREE.Mesh(disc, iris), new THREE.Mesh(dome, glass));
    root.add(g);
  }
  return root;
}

/** Free what eyeMeshes made. */
export function disposeEyes(root: THREE.Object3D) {
  const seen = new Set<unknown>();
  root.traverse((o) => {
    const m = o as THREE.Mesh;
    if (!m.isMesh) return;
    for (const x of [m.geometry, m.material as THREE.Material]) {
      if (seen.has(x)) continue;
      seen.add(x);
      if (x instanceof THREE.MeshStandardMaterial) x.map?.dispose();
      x.dispose();
    }
  });
}
