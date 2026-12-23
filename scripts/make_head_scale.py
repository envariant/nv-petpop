#!/usr/bin/env python3
"""Each breed's real head size, relative to the Labrador's: a scale built from published breed data, not from the meshes.

    python scripts/make_head_scale.py [--research data/breeds/dog_head_research.json] [--out data/breeds/dog_head_scale.json]

The research file (what the breed standards and three measured datasets say, with sources) is the input. Each breed's
head is estimated as a length and a width, in cm, then reduced to one size:

  body       the breed's mean weight M (the mean of the male and female ranges). Weight, not height, so that a
             short-legged breed (basset, dachshund, corgi) is as big as its bulk.
  muzzle     m, the muzzle's share of the head's length (nose to stop over nose to occiput): measured (Packer 2015)
             for the short-faced breeds it covers, else what the breed standard states ("skull and muzzle of equal
             length" is 0.5), else the median of the standards that state it for the breed's skull type.
  cranium    C, stop to occiput, the part of the head that tracks body size: C = a * M^b, fitted (log-log least
             squares) to the breeds whose standard states the head's length as a share of the height at withers, with
             C = that length * (1 - m).
  length     L = the standard's stated length (share x height at withers) where it states one, else C / (1 - m): a long
             muzzle lengthens the head, a short one shortens it.
  width      W = L * CI / 100, CI the cephalic index (zygomatic width over occiput-to-nose length): measured (McGreevy
             2013, Bognar 2021) where it was, else predicted from m by a line fitted to the breeds that have both.
  wording    the standard's own word on the head's size against the body ("massive", "large in proportion", "small
             in proportion"), as a factor on L and W, fitted to the breeds whose standards give both the words and a
             length, and kept small where they don't say much.
  size       S = sqrt(L * W), the head's mean span, and scale = S / S of the Labrador.

So the scale is body size times proportion: two breeds of one weight differ by their muzzles, their skulls' breadth and
what their standards say about their heads. head_to_body is the proportion alone: S / M^(1/3), relative to the
Labrador's. Every entry says where each of its inputs came from.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = "labrador"
JUDGEMENTS = ("small", "moderate", "large", "very_large")
# The Packer 2015 breeds the library knows by other names: the UK's Griffon Bruxellois covers all three griffons.
CFR_ALIASES = {"griffon_belge": "brussels_griffon", "petit_brabancon": "brussels_griffon", "chihuahua_longcoat": "chihuahua"}
CI_ALIASES = {"chihuahua_longcoat": "chihuahua"}


def mean_of(sizes: dict) -> float:
    """The mean of a {male: [min, max], female: [min, max]} range, reading a missing end as the other one."""
    mids = []
    for sex in ("male", "female"):
        lo, hi = (sizes.get(sex) or [None, None])[:2]
        if lo is None and hi is None:
            continue
        mids.append(((lo if lo is not None else hi) + (hi if hi is not None else lo)) / 2)
    return float(np.mean(mids))


def muzzle_share(b: dict, cfr: dict, by_type: dict) -> tuple[float, str]:
    """The muzzle's share of the head's length, and where it came from. The standard comes first: it is the breed's
    ideal, and Packer's tape follows the cranium's curve, which lengthens it against the straight muzzle."""
    if b.get("muzzle_to_head_length") is not None:
        return float(b["muzzle_to_head_length"]), "standard"
    key = CFR_ALIASES.get(b["breed_id"], b["breed_id"])
    if key in cfr:
        r = float(np.mean(cfr[key]))
        return r / (1 + r), "measured (Packer 2015)"
    return by_type[b["skull_type"]], f"median of the {b['skull_type']} standards"


def build(research: dict) -> dict:
    """Every breed's head, and the fits behind them."""
    breeds = research["breeds"]
    cfr = research["literature"]["packer_2015"]["cfr"]
    ci_by_id = {b["breed_id"]: (b["cephalic_index"], b["cephalic_index_source"])
                for b in breeds if b.get("cephalic_index") is not None}

    stated: dict[str, list[float]] = {}
    for b in breeds:
        if b.get("muzzle_to_head_length") is not None:
            stated.setdefault(b["skull_type"], []).append(b["muzzle_to_head_length"])
    by_type = {t: float(np.median(v)) for t, v in sorted(stated.items())}

    rows = {}
    for b in breeds:
        m, m_from = muzzle_share(b, cfr, by_type)
        ci = ci_by_id.get(CI_ALIASES.get(b["breed_id"], b["breed_id"]))
        rows[b["breed_id"]] = dict(b=b, M=mean_of(b["weight_kg"]), H=mean_of(b["height_cm"]), m=m, m_from=m_from, ci=ci)

    # The cranium against body weight and the standard's words, from the breeds whose standards state the head's
    # length: log C = a + b log M + w [the words say "large"]. "moderate" is the baseline; "small" is the inverse of
    # "large" and "very_large" half a step beyond it, since no standard pairs those words with a stated length.
    fit = [r for r in rows.values() if r["b"].get("head_length_to_withers") is not None]
    for r in fit:
        r["L_stated"] = r["b"]["head_length_to_withers"] * r["H"]
    words = sorted({r["b"]["head_to_body_judgement"] for r in fit})
    assert set(words) <= {"moderate", "large"}, f"the fit has no factor for {words}"
    X = np.array([[1.0, math.log(r["M"]), float(r["b"]["head_to_body_judgement"] == "large")] for r in fit])
    y = np.array([math.log(r["L_stated"] * (1 - r["m"])) for r in fit])
    (a_log, b_exp, step), *_ = np.linalg.lstsq(X, y, rcond=None)
    r2 = 1 - np.var(y - X @ [a_log, b_exp, step]) / np.var(y)
    word = {"small": math.exp(-step), "moderate": 1.0, "large": math.exp(step), "very_large": math.exp(1.5 * step)}

    # The cephalic index against the muzzle's share, from the breeds that have both.
    both = [r for r in rows.values() if r["ci"] is not None]
    ci_slope, ci_icpt = np.polyfit([r["m"] for r in both], [r["ci"][0] for r in both], 1)
    ci_r2 = 1 - (np.var([r["ci"][0] - (ci_icpt + ci_slope * r["m"]) for r in both])
                 / np.var([r["ci"][0] for r in both]))

    for r in rows.values():
        j = r["b"]["head_to_body_judgement"]
        r["C"] = math.exp(a_log) * r["M"] ** b_exp * word[j]
        if "L_stated" in r:
            r["L"], r["L_from"] = r["L_stated"], "standard: its share of the height at withers"
        else:
            r["L"], r["L_from"] = r["C"] / (1 - r["m"]), "cranium fit over (1 - muzzle share)"
        r["CI"], r["CI_from"] = (r["ci"] if r["ci"] is not None
                                 else (ci_icpt + ci_slope * r["m"], "predicted from the muzzle share"))
        r["W"] = r["L"] * r["CI"] / 100
        r["S"] = math.sqrt(r["L"] * r["W"])
    ref = rows[REFERENCE]
    for r in rows.values():
        r["scale"] = r["S"] / ref["S"]
        r["head_to_body"] = (r["S"] / r["M"] ** (1 / 3)) / (ref["S"] / ref["M"] ** (1 / 3))
    return dict(rows=rows, fit=fit,
                cranium={"a_cm": round(math.exp(a_log), 4), "b": round(float(b_exp), 4), "r2": round(float(r2), 3),
                         "n": len(fit), "breeds": sorted(r["b"]["breed_id"] for r in fit)},
                words={k: round(v, 4) for k, v in word.items()},
                cephalic_index_line={"slope": round(float(ci_slope), 3), "intercept": round(float(ci_icpt), 3),
                                     "r2": round(float(ci_r2), 3), "n": len(both)},
                muzzle_by_skull_type={k: round(v, 3) for k, v in by_type.items()})


def check(rows: dict, anchors: dict) -> list[dict]:
    """The scale against measured skulls (Mason 2024): each breed's skull length over the Saint Bernard's, beside the
    scale's ratio of the same two breeds."""
    ref = "saint_bernard"
    return [{"breed_id": k, "measured_ratio": round(v / anchors[ref], 3),
             "scale_ratio": round(rows[k]["scale"] / rows[ref]["scale"], 3)} for k, v in anchors.items() if k != ref]


def document(research: dict, res: dict) -> dict:
    rows = res["rows"]
    r1 = lambda v: round(float(v), 1)  # noqa: E731
    return {
        "version": "head-scale-1",
        "species": "dog",
        "derived_from": "dog_head_research.json (scripts/make_head_scale.py)",
        "reference": REFERENCE,
        "about": ("scale: the breed's real head size (the mean of its length and width, nose to occiput and across the "
                  "cheekbones) over the Labrador's. head_to_body: the same over body size (weight^(1/3)), relative to the "
                  "Labrador's, i.e. the proportion alone. Inputs are researched (dog_head_research.json); length and "
                  "width are estimated in cm from them as the script's docstring says, and every entry names the "
                  "source of each input."),
        "model": {k: res[k] for k in ("cranium", "words", "cephalic_index_line", "muzzle_by_skull_type")},
        "check": {"against": research["literature"]["mason_2024"]["cite"],
                  "rows": check(rows, research["literature"]["mason_2024"]["condylobasal_mm"])},
        "breeds": {
            k: {"breed_id": k, "label": r["b"]["label"], "scale": round(r["scale"], 3),
                "head_to_body": round(r["head_to_body"], 3),
                "head_cm": {"length": r1(r["L"]), "width": r1(r["W"])},
                "inputs": {"weight_kg": r1(r["M"]), "height_cm": r1(r["H"]),
                           "muzzle_share": round(r["m"], 3), "muzzle_from": r["m_from"],
                           "cephalic_index": r1(r["CI"]), "cephalic_index_from": r["CI_from"],
                           "length_from": r["L_from"], "words": r["b"]["head_to_body_judgement"],
                           "standard": r["b"]["standard"]}}
            for k, r in rows.items()},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--research", type=Path, default=ROOT / "data/breeds/dog_head_research.json")
    ap.add_argument("--out", type=Path, default=ROOT / "data/breeds/dog_head_scale.json")
    args = ap.parse_args()
    research = json.loads(args.research.read_text())
    doc = document(research, build(research))
    args.out.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(doc["model"], indent=1))
    for row in doc["check"]["rows"]:
        print(f"check {row['breed_id']}: measured {row['measured_ratio']}, scale {row['scale_ratio']} of the Saint Bernard")
    for e in sorted(doc["breeds"].values(), key=lambda e: e["scale"]):
        print(f"{e['breed_id']:27} scale {e['scale']:.2f}  head/body {e['head_to_body']:.2f}  "
              f"{e['head_cm']['length']:4.1f} x {e['head_cm']['width']:4.1f} cm  {e['inputs']['weight_kg']:5.1f} kg")
    print(f"wrote {args.out.relative_to(ROOT) if args.out.is_relative_to(ROOT) else args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
