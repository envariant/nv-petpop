#!/usr/bin/env python3
"""Build the proxy library releases from the proxy base meshes (BRIEF Section 16, M7):
fixtures/library/release-dog-1.tar and release-cat-1.tar.

No GenAI: the proxy library has one mesh per species, the template itself, and every family and
part variant is built on it: part variants are region deltas made from the template's own shape keys, one per
enumeration value the breed presets use (vocab.json maps each value to shape-key weights), so every preset has a
matching part; families are full-mesh body and head variants, so every breed shares this one mesh and the release
says so. Shells are the accessory library on its sockets; pattern layers are the ten masks of
petpop_library.patterns, rasterised in the mesh's UVs. Studio replaces this with curated parts in M8; the kiosk cannot tell the
difference because both arrive as signed release bundles.

The dog release also carries a part kit (release 3.0) for one breed (KIT_BREED), built by Studio's own
part library from the proxy parts (fixtures/parts/dog), each given side-projection UVs, with masks drawn in those UVs
(white socks, chest and blaze), a texture, and a second torso shape; so the customer app and its tests have a figure
of parts to design. It also carries a head-only kit for BUST_BREED, the proxy head alone with colour
region masks as scripts/derive_head_regions.py makes them (markings, markings_c, eye, nose): a bust to design. Its
files are also written to fixtures/parts/dog_bust/ for Studio's bust mode. Each kit carries its
thumbnail, and the bust's head its eyes (the proxy's two eye spheres).

    python scripts/make_proxy_library.py [dog|cat ...]
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import backend  # noqa: E402,F401  (puts packages/*/python on sys.path)

from petpop_core.breeds import all_breeds  # noqa: E402
from petpop_core.vocab import vocab  # noqa: E402
from petpop_library import accessories, content, figure, release  # noqa: E402
from petpop_library.atlas import mesh_texel_map  # noqa: E402
from petpop_library.deltas import encode, region_weights  # noqa: E402
from petpop_library.meshkit import load_base  # noqa: E402
from petpop_library.patterns import CHANNELS, PATTERNS, build_masks  # noqa: E402

OUT = ROOT / "fixtures" / "library"
ATLAS = 1024
CREATED_AT = "2026-10-29T00:00:00Z"  # fixed, so rebuilding gives byte-identical bundles
KIT_BREED = "labrador"
KIT_TEXTURE = {"base": {"name": "yellow", "hex": "#E2B76E"}, "secondary": {"name": "white", "hex": "#EFE6D9"}, "tertiary": None,
               "pattern": "solid", "markings": ["white_chest"]}
BUST_BREED = "shiba_inu"
BUST_TEXTURE = {"base": {"name": "tan", "hex": "#B8763A"}, "secondary": {"name": "white", "hex": "#EFE6D9"},
                "tertiary": {"name": "black", "hex": "#292826"}, "pattern": "markings", "markings": ["coat_b", "own_ears"],
                "colours": {"brows": {"name": None, "hex": "#C47832"}, "coat_b": {"name": "liver", "hex": "#603112"}}}
# the bust's vector map, for drawing its artwork at the customer's size: a real step 07 map standing in,
# as the proxy head has no map of its own, so the brows land where the beagle's would on its UVs
BUST_MAP = ROOT / "fixtures" / "artwork" / "beagle.map.json"
SHELLS = [("collar", "Collar", "neck", "#DD3333"), ("bandana", "Bandana", "neck", "#3366CC"), ("bow", "Bow", "head", "#E04A8A"),
          ("hat", "Party hat", "head", "#F2C230"), ("glasses", "Glasses", "face", "#1E1B1A")]
REGION_SLOTS = {"ears": ["ears.shape", "ears.size"], "tail": ["tail.type", "tail.length"], "muzzle": ["head.muzzle_length", "head.brachycephalic"],
                "legs": ["body.leg_length"]}
HEAD_PARTS = [("head_classic", "Classic head", {}), ("head_big", "Big head", {"head_scale": 0.6}), ("head_small", "Small head", {"head_scale": -0.4})]


def slot_weights(species: str, slot: str, value) -> dict[str, float]:
    """Shape-key weights of one slot value, with the species' substitutes applied (as vocab.morph_weights does)."""
    v = vocab()
    entry = v["slots"][slot][str(value).lower() if isinstance(value, bool) else value]
    targets, subs = v["morph_targets"][species], v["species_substitutes"].get(species, {})
    out: dict[str, float] = {}
    for name, w in entry["morph"].items():
        if name in targets:
            out[name] = out.get(name, 0.0) + float(w)
        for sub, k in subs.get(name, {}).items():
            if sub in targets:
                out[sub] = out.get(sub, 0.0) + float(w) * k
    return out


def get(preset: dict, path: str):
    node = preset
    for part in path.split("."):
        node = node.get(part) if isinstance(node, dict) else None
    return node


def label(slot: str, value) -> str:
    return {"ears.shape": "{} ears", "ears.size": "{} ears", "tail.type": "{} tail", "tail.length": "{} tail",
            "head.muzzle_length": "{} muzzle", "head.brachycephalic": "Flat face", "body.leg_length": "{} legs"}[slot].format(
        str(value).replace("_", " ").capitalize())


def build(species: str) -> Path:
    base = load_base(species)
    mesh = figure.from_template(base, base.co)
    breeds = all_breeds(species)
    files: dict[str, bytes] = {}
    region_deltas, families, shell_parts, pattern_layers = [], [], [], []

    def add_delta(pid: str, name: str, region: str, weights: dict[str, float], tags: list[str]) -> None:
        d = content.delta_from_weights(base, weights, region)
        files[f"deltas/{pid}.f16"] = encode(d)
        files[f"thumbs/{pid}.png"] = content.thumbnail(base, base.co + d, content.highlight(base, region_weights(base, region)))
        region_deltas.append({"id": pid, "name": name, "region": region, "mesh_id": mesh.mesh_id, "delta": f"deltas/{pid}.f16", "tags": tags, "version": 1,
                              "thumbnail": f"thumbs/{pid}.png", "source_job": None, "curator_score": None})

    # Region deltas: one per slot value the species' presets use (plus the neutral "classic" part per region).
    for region, slots in REGION_SLOTS.items():
        add_delta(f"{region}_classic", f"Classic {region}", region, {}, [])
        for slot in slots:
            values = sorted({str(get(b["preset"], slot)).lower() for b in breeds if get(b["preset"], slot) is not None})
            for value in values:
                key = value if slot != "head.brachycephalic" else value == "true"
                w = slot_weights(species, slot, key)
                if not any(w.values()):
                    continue
                add_delta(f"{region}_{slot.split('.')[-1]}_{value}".replace("brachycephalic_true", "flat"), label(slot, value), region, w,
                          [f"{slot}:{value}"])
    for pid, name, w in HEAD_PARTS:
        add_delta(pid, name, "head", w, [])

    # Families: full-mesh body (and, for dogs, head) variants with breeds assigned from their presets.
    fam_defs = [("standard", "Standard", {}), ("stocky", "Stocky", slot_weights(species, "body.build", "stocky")),
                ("slim", "Slim", slot_weights(species, "body.build", "slim"))]
    if "brachy" in vocab()["morph_targets"][species]:
        fam_defs.append(("brachy", "Flat-faced", {**slot_weights(species, "head.brachycephalic", True), "head_scale": 0.3}))
    defaults = {"ears": "ears_classic", "tail": "tail_classic", "muzzle": "muzzle_classic", "head": "head_classic", "legs": "legs_classic"}
    for fid, name, w in fam_defs:
        d = content.delta_from_weights(base, w)
        files[f"deltas/family_{fid}.f16"] = encode(d)
        files[f"thumbs/family_{fid}.png"] = content.thumbnail(base, base.co + d)
        members = []
        for b in breeds:
            brachy = bool(get(b["preset"], "head.brachycephalic"))
            build_ = get(b["preset"], "body.build") or "standard"
            fam = "brachy" if brachy and any(f[0] == "brachy" for f in fam_defs) else build_
            if fam == fid:
                members.append(b["id"])
        families.append({"id": f"family_{fid}", "name": name, "mesh_id": mesh.mesh_id, "delta": f"deltas/family_{fid}.f16", "default_parts": defaults,
                         "breeds": members, "tags": [f"body.build:{fid}"] if fid != "brachy" else ["head.brachycephalic:true"],
                         "version": 1, "thumbnail": f"thumbs/family_{fid}.png", "source_job": None})

    # Shell parts: the accessory library on its sockets.
    lib = accessories.library()
    for kind, name, socket, colour in SHELLS:
        if kind not in lib:
            continue
        v, f = lib[kind]
        import trimesh  # noqa: PLC0415

        files[f"shells/{kind}.glb"] = trimesh.Trimesh(v, f, process=False).export(file_type="glb")
        files[f"thumbs/shell_{kind}.png"] = content.mesh_thumbnail(v, f, colour)
        shell_parts.append({"id": f"shell_{kind}", "name": name, "socket": socket, "kind": kind, "mesh": f"shells/{kind}.glb",
                            "default_colour": colour, "tags": [f"accessory:{kind}"], "version": 1, "thumbnail": f"thumbs/shell_{kind}.png"})

    # The mesh, with its pattern masks packed four to a PNG (eye and nose in the last file).
    entry, mfiles = content.mesh_entry(mesh, f"Classic {species}", [], size=ATLAS)
    files.update(mfiles)
    masks = build_masks(mesh, mesh_texel_map(mesh, ATLAS))
    channels = {name: i for i, name in enumerate(CHANNELS)}
    for p in PATTERNS:
        ch = channels[p.id]
        files[f"thumbs/pattern_{p.id}.png"] = content.pattern_thumbnail(base, masks, f"pattern_{p.id}", ch, p.coverage[2], p.colour)
        pattern_layers.append({"id": f"pattern_{p.id}", "name": p.name, "channel": ch, "default_colour": p.colour,
                               "coverage": {"min": p.coverage[0], "max": p.coverage[1], "default": p.coverage[2]},
                               "tags": [f"marking:{p.id}"], "version": 1, "thumbnail": f"thumbs/pattern_{p.id}.png"})

    kits, kit_masks, maps, artworks = [], [], [], []
    if species == "dog":
        from petpop_library.packer import kit_files  # noqa: PLC0415

        store, kit_doc, mask_rows = proxy_kit()
        bust_store, bust_doc, bust_masks, bust_maps = proxy_bust_kit()
        stores = {**{m["key"]: store for m in mask_rows}, **{m["key"]: bust_store for m in bust_masks},
                  **{p["mesh"]["file"]: store for p in kit_doc["parts"]}, **{p["mesh"]["file"]: bust_store for p in bust_doc["parts"]}}
        kits, kit_masks, kfiles = kit_files([{"label": "Labrador Retriever", "doc": kit_doc}, {"label": "Shiba Inu", "doc": bust_doc}],
                                            mask_rows + bust_masks, lambda key: stores[key].get(key))
        files.update(kfiles)
        from petpop_library import artwork as AW  # noqa: PLC0415

        for mp in bust_maps:
            maps.append({"uv_layout": mp["uv_layout"], "file": f"maps/{mp['uv_layout']}.json"})
            files[maps[-1]["file"]] = bust_store.get(mp["key"])
        artworks = AW.catalogue()
    m = content.manifest(species, 1, mesh.schema_version, "make_proxy_library.py", CREATED_AT, [entry], families,
                         region_deltas, shell_parts, pattern_layers,
                         notes="Proxy library on the proxy template mesh (no GenAI). Replaced by Studio releases (M8).",
                         kits=kits, masks=kit_masks, maps=maps, artworks=artworks)
    from petpop_library import thumbnails  # noqa: PLC0415
    from petpop_library.packer import add_thumbnails  # noqa: PLC0415

    add_thumbnails(m, files, thumbnails.kit_thumbnails)   # each kit's thumbnail, as a Studio publish draws it
    bundle = release.pack(m, files, key=release.DEV_RELEASE_KEY.encode())
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"release-{species}-1.tar"
    out.write_bytes(bundle)
    print(f"{out.relative_to(ROOT)}: {len(families)} families, {len(region_deltas)} region deltas, {len(shell_parts)} shells, "
          f"{len(pattern_layers)} patterns, {len(bundle) / 1e6:.1f} MB")
    return out


def side_uv(v: np.ndarray) -> np.ndarray:
    """UVs by projection from the side (glTF frame): u from back to front, v from bottom to top of the part."""
    lo, hi = v.min(0), v.max(0)
    span = np.maximum(hi - lo, 1e-6)
    return np.stack([(v[:, 2] - lo[2]) / span[2], (v[:, 1] - lo[1]) / span[1]], axis=1)


def artwork_png(map_path: Path, name: str) -> bytes:
    """An artwork's mask at its default size on a vector map, 256 px (step 08 draws them at 1024): the map's own (a
    coat layer) or the catalogue's; own_<region>, the coat's pieces that switch turns on."""
    import io  # noqa: PLC0415
    import json  # noqa: PLC0415

    from PIL import Image  # noqa: PLC0415

    from petpop_library import artwork as AW  # noqa: PLC0415

    vm = json.loads(map_path.read_text())
    if AW.is_switch(name):
        art = {"name": name, "features": [{k: v for k, v in f.items() if k != "when"} for a in vm["artworks"]
                                          for f in a["features"] if f.get("when") == name]}
    else:
        art = AW.own_artwork(vm, name) or next(a for a in AW.catalogue() if a["name"] == name)
    buf = io.BytesIO()
    Image.fromarray(AW.mask(vm, art, 256), "L").save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def mask_png(fn) -> bytes:
    """A 256 px mask from fn(u, v) -> bool over the template's UV square (image rows top down: row 0 is v = 1)."""
    import io  # noqa: PLC0415

    from PIL import Image  # noqa: PLC0415

    n = 256
    u, v = np.meshgrid((np.arange(n) + 0.5) / n, 1 - (np.arange(n) + 0.5) / n)
    buf = io.BytesIO()
    Image.fromarray(np.where(fn(u, v), 255, 0).astype(np.uint8), "L").save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def proxy_kit():
    """The fixture kit, made the way Studio makes one: the proxy parts uploaded (in place, so not rescaled), masks,
    a texture and a second torso shape set, then committed. Returns (store, committed kit document, mask rows)."""
    import json  # noqa: PLC0415
    import tempfile  # noqa: PLC0415

    import trimesh  # noqa: PLC0415

    from backend.api import models as m  # noqa: PLC0415
    from backend.api.db import session_factory  # noqa: PLC0415
    from backend.api.part_library import PartLibrary  # noqa: PLC0415
    from backend.api.store import LocalStore  # noqa: PLC0415

    tmp = Path(tempfile.mkdtemp(prefix="pp-kit-"))
    lib = PartLibrary(session_factory(f"sqlite:///{tmp / 'kit.db'}"), LocalStore(tmp / "store"), "fixture")
    files = []
    for p in sorted((ROOT / "fixtures" / "parts" / "dog").glob("mixed__*.glb")):
        mesh = trimesh.load(p, force="mesh", process=False)
        mesh.visual = trimesh.visual.TextureVisuals(uv=side_uv(np.asarray(mesh.vertices)))
        files.append((p.name.replace("mixed__", f"{KIT_BREED}__"), mesh.export(file_type="glb")))
    head = f"dog-{KIT_BREED}-head-1"
    files += [(f"dog-front_leg-1__white_socks.png", mask_png(lambda u, v: v < 0.35)),
              (f"dog-hind_leg-1__white_socks.png", mask_png(lambda u, v: v < 0.3)),
              (f"dog-torso-1__white_chest.png", mask_png(lambda u, v: (u > 0.72) & (v < 0.55))),
              (f"{head}__white_blaze.png", mask_png(lambda u, v: (u > 0.62) & (v > 0.35) & (v < 0.85))),
              (f"{head}__nose.png", mask_png(lambda u, v: (u > 0.94) & (v > 0.35) & (v < 0.6)))]
    lib.upload("dog", files, "fixture", scale=False)
    kit = lib.kit("dog", KIT_BREED)
    torso = next(p for p in kit.parts if p.kind == "torso" and p.variant == kit.defaults["torso"])
    stocky = m.TorsoPreset(preset_id="stocky", label="Stocky", stretch=[1.18, 1.0, 0.92], sockets={})
    lib.setup("dog", KIT_BREED, m.PartKitSetup(texture=m.BreedTexture(**KIT_TEXTURE),
                                                  presets={f"torso/{torso.variant}": [m.TorsoPreset(preset_id="default", label="Standard"), stocky]}))
    lib.commit("dog", KIT_BREED, "make_proxy_library.py")
    doc = lib.committed("dog", KIT_BREED)
    doc["committed_at"] = CREATED_AT  # fixed, so rebuilding gives byte-identical bundles
    for p in doc["parts"]:
        p["part_id"] = f"{p['kind']}_{p['variant']}"
    _, masks = lib.release_items("dog")
    return lib.store, json.loads(json.dumps(doc)), masks


def proxy_bust_kit():
    """The head-only fixture kit: the proxy head alone, in a part library of its own (so no shared body
    makes it a full kit), with region masks in its side-projection UVs and the regions' texture, a vector map and the
    brows artwork drawn on it, committed. Returns (store, committed kit document, mask rows, map rows)."""
    import json  # noqa: PLC0415
    import tempfile  # noqa: PLC0415

    import trimesh  # noqa: PLC0415

    from backend.api import models as m  # noqa: PLC0415
    from backend.api.db import session_factory  # noqa: PLC0415
    from backend.api.part_library import PartLibrary  # noqa: PLC0415
    from backend.api.store import LocalStore  # noqa: PLC0415

    tmp = Path(tempfile.mkdtemp(prefix="pp-bust-"))
    lib = PartLibrary(session_factory(f"sqlite:///{tmp / 'kit.db'}"), LocalStore(tmp / "store"), "fixture")
    mesh = trimesh.load(ROOT / "fixtures" / "parts" / "dog" / "mixed__head.glb", force="mesh", process=False)
    uv = side_uv(np.asarray(mesh.vertices))
    # the eyes (two small spheres) get an island of their own in an unused corner, so their mask paints them alone
    label = trimesh.graph.connected_component_labels(mesh.face_adjacency, node_count=len(mesh.faces))
    spheres = []
    for c in np.unique(label):
        vi = np.unique(mesh.faces[label == c])
        cu, cv = uv[vi].mean(0)
        if 0.68 < cu < 0.86 and 0.4 < cv < 0.56:
            lo, hi = uv[vi].min(0), uv[vi].max(0)
            uv[vi] = [0.7, 0.88] + (uv[vi] - lo) / np.maximum(hi - lo, 1e-6) * [0.2, 0.1]
            spheres.append(np.asarray(mesh.vertices)[vi])
    # its eyes (release 3.4): a circle of each sphere's radius on its front, looking out from the head's centre
    # (glTF: +X its left), a little in front of it: a real head's circle lies over its eye's socket, but a sphere would
    # hide an iris at its centre or poke through one on its front
    mid = np.asarray(mesh.vertices).mean(0)
    circle: dict = {"radius": float(np.mean([np.ptp(s, 0).max() / 2 for s in spheres]))}
    for s in spheres:
        c = (s.min(0) + s.max(0)) / 2
        axis = (c - mid) / np.linalg.norm(c - mid)
        side = "L" if c[0] > 0 else "R"
        circle[f"centre_{side}"], circle[f"axis_{side}"] = (c + axis * circle["radius"] * 1.15).tolist(), axis.tolist()
    mesh.visual = trimesh.visual.TextureVisuals(uv=uv)
    head = f"dog-{BUST_BREED}-head-1"
    files = [(f"{BUST_BREED}__head.glb", mesh.export(file_type="glb")),
             (f"{head}__markings.png", mask_png(lambda u, v: (u > 0.55) & (v < 0.38))),  # the muzzle and chin
             (f"{head}__markings_c.png", mask_png(lambda u, v: (u < 0.3) & (v > 0.6))),  # the back of the head
             (f"{head}__eye.png", mask_png(lambda u, v: (u > 0.69) & (u < 0.91) & (v > 0.87))),  # the eyes' island
             (f"{head}__nose.png", mask_png(lambda u, v: (u > 0.9) & (v > 0.28) & (v < 0.4))),
             (f"{head}__brows.png", artwork_png(BUST_MAP, "brows")),
             (f"{head}__coat_b.png", artwork_png(BUST_MAP, "coat_b")),   # the beagle's coat
             (f"{head}__own_ears.png", artwork_png(BUST_MAP, "own_ears")),
             (f"{head}__map.json", BUST_MAP.read_bytes())]
    bust_dir = ROOT / "fixtures" / "parts" / "dog_bust"  # the same files for Studio's bust tests and story
    bust_dir.mkdir(parents=True, exist_ok=True)
    for name, data in files:
        (bust_dir / name).write_bytes(data)
    lib.upload("dog", files, "fixture", scale=False)
    lib.setup("dog", BUST_BREED, m.PartKitSetup(texture=m.BreedTexture(**BUST_TEXTURE)))
    lib.set_eyes("dog", BUST_BREED, circle)
    lib.commit("dog", BUST_BREED, "make_proxy_library.py")
    doc = lib.committed("dog", BUST_BREED)
    assert doc["scope"] == "head", doc["scope"]
    doc["committed_at"] = CREATED_AT
    for p in doc["parts"]:
        p["part_id"] = f"{p['kind']}_{p['variant']}"
    _, masks = lib.release_items("dog")
    return lib.store, json.loads(json.dumps(doc)), masks, lib.release_maps("dog")


if __name__ == "__main__":
    for sp in [a for a in sys.argv[1:] if a in ("dog", "cat")] or ["dog", "cat"]:
        build(sp)
