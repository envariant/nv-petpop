"""The dog in each candidate photograph: OWLv2 finds the dogs and their heads, SAM cuts the best dog out, Florence-2
describes the photograph.

    PYTHON_WITH_TORCH segment_dogs.py <photos_dir> <masks_dir> [breed ...]

Run by side_profiles.py segment with the torch interpreter and HF_HUB_OFFLINE=1: the three models are read from the
local Hugging Face cache, never downloaded. Writes, per photograph, <masks>/<breed>/<NN>.png (the dog, white) and
<NN>.json (the boxes, their scores, how many dogs OWLv2 saw, the caption). A photograph already done is skipped.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from transformers import (AutoModelForCausalLM, AutoProcessor, Owlv2ForObjectDetection, Owlv2Processor, SamModel,
                          SamProcessor)

PHOTOS, MASKS = Path(sys.argv[1]), Path(sys.argv[2])
ONLY = set(sys.argv[3:])
DEV = "mps" if torch.backends.mps.is_available() else "cpu"
QUERIES = ["a photo of a dog", "the head of a dog"]

owl_p = Owlv2Processor.from_pretrained("google/owlv2-base-patch16-ensemble")
owl = Owlv2ForObjectDetection.from_pretrained("google/owlv2-base-patch16-ensemble").to(DEV).eval()
sam_p = SamProcessor.from_pretrained("facebook/sam-vit-base")
sam = SamModel.from_pretrained("facebook/sam-vit-base").to(DEV).eval()
# Florence-2 describes each photograph, so the pick can tell a dog standing from one lying, sitting or carrying
# something. Its code comes with the checkpoint (trust_remote_code), from the same local cache.
flo_p = AutoProcessor.from_pretrained("microsoft/Florence-2-base", trust_remote_code=True)
flo = AutoModelForCausalLM.from_pretrained("microsoft/Florence-2-base", trust_remote_code=True,
                                           torch_dtype=torch.float32, attn_implementation="eager").to(DEV).eval()


def caption(im: Image.Image) -> str:
    x = flo_p(text="<DETAILED_CAPTION>", images=im, return_tensors="pt").to(DEV)
    ids = flo.generate(input_ids=x["input_ids"], pixel_values=x["pixel_values"], max_new_tokens=60, num_beams=1,
                       do_sample=False, use_cache=False)       # its cache does not fit this transformers' generate
    return flo_p.batch_decode(ids, skip_special_tokens=True)[0].strip()


def iou(a, b) -> float:
    x0, y0, x1, y1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    area = lambda r: (r[2] - r[0]) * (r[3] - r[1])
    return inter / (area(a) + area(b) - inter + 1e-9)


@torch.no_grad()
def one(photo: Path, out: Path) -> dict:
    im = Image.open(photo).convert("RGB")
    w, h = im.size
    x = owl_p(text=[QUERIES], images=im, return_tensors="pt").to(DEV)
    r = owl_p.post_process_grounded_object_detection(owl(**x), threshold=0.08, target_sizes=torch.tensor([[max(w, h)] * 2]))[0]
    found = [(float(s), int(l), [float(v) for v in b]) for s, l, b in zip(r["scores"], r["labels"], r["boxes"])]
    dogs = sorted([f for f in found if f[1] == 0], reverse=True)
    meta = {"size": [w, h], "dog": None}
    if not dogs:
        return meta
    score, _, box = dogs[0]
    box = [max(0.0, box[0]), max(0.0, box[1]), min(w, box[2]), min(h, box[3])]
    others = [d for d in dogs[1:] if d[0] > 0.5 * score and iou(d[2], box) < 0.3]
    cx = lambda b: ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
    heads = sorted([f for f in found if f[1] == 1 and box[0] <= cx(f[2])[0] <= box[2] and box[1] <= cx(f[2])[1] <= box[3]],
                   reverse=True)
    s = sam_p(im, input_boxes=[[box]], return_tensors="pt")
    s = {k: (v.float() if v.dtype == torch.float64 else v).to(DEV) for k, v in s.items()}
    o = sam(**s, multimask_output=True)
    masks = sam_p.image_processor.post_process_masks(o.pred_masks.cpu(), s["original_sizes"].cpu(),
                                                     s["reshaped_input_sizes"].cpu())[0][0]
    k = int(o.iou_scores[0, 0].argmax())
    Image.fromarray((masks[k].numpy() > 0).astype(np.uint8) * 255).save(out.with_suffix(".png"))
    meta["caption"] = caption(im)
    meta |= {"dog": {"box": box, "score": score}, "other_dogs": len(others),
             "head": {"box": heads[0][2], "score": heads[0][0]} if heads else None,
             "sam_iou": float(o.iou_scores[0, 0, k])}
    return meta


for d in sorted(p for p in PHOTOS.iterdir() if p.is_dir() and (not ONLY or p.name in ONLY)):
    od = MASKS / d.name
    od.mkdir(parents=True, exist_ok=True)
    n = 0
    for photo in sorted(d.glob("*.jpg")):
        out = od / photo.stem
        done = json.loads(out.with_suffix(".json").read_text()) if out.with_suffix(".json").exists() else {}
        if done and "error" not in done and ("caption" in done or not done.get("dog")):
            continue
        try:
            meta = one(photo, out)
        except Exception as e:  # a photograph that will not open or segment is noted, not fatal
            meta = {"error": str(e)}
        out.with_suffix(".json").write_text(json.dumps(meta))
        n += 1
    print(f"{d.name:28s} {n:3d} segmented", flush=True)
