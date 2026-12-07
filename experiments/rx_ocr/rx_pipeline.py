"""Read a handwritten prescription page with the three trained models.

  page image
    -> ① detector       boxes: medicine, dosage_en, dosage_ur, numeric, text
    -> ② TrOCR reader   text of every medicine and English dose box
    -> ③ Urdu classifier meanings of every Urdu dose box (morning, night, after_meal, ...)
    -> assembly         each dose linked to its medicine; medicine names matched to the drug list
    -> result           medicines in reading order, each with a confidence and a needs_review flag

The result is a suggestion for a person to confirm, never a final prescription: anything the
models are unsure about is flagged for review.

Usage (one page):
  python rx_pipeline.py page.jpg                                  # prints the result as JSON
  python rx_pipeline.py page.jpg --reader models/reader_small/best --device cpu

Python:
  from rx_pipeline import RxPipeline
  rx = RxPipeline.load()            # default model paths under models/
  result = rx.read(PIL.Image.open("page.jpg"))
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import statistics
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageOps
from rapidfuzz import fuzz, process

from bhcp_common import DETECTOR_CLASSES, URDU_LABELS, normalize_drug_name

HERE = Path(__file__).resolve().parent
DEFAULT_DETECTOR = HERE / "models" / "detector" / "best.pt"
DEFAULT_READER = HERE / "models" / "reader_base" / "best"
DEFAULT_URDU = HERE / "models" / "urdu" / "best.pt"
DEFAULT_DRUGS = HERE / "data" / "drug_names_all.csv"
FALLBACK_DRUGS = HERE / "data" / "drug_names.csv"

MAX_SIDE = 2048     # the detector was trained on pages scaled to this
CROP_PAD = 4        # same padding as the training crops

# Review thresholds. A medicine is accepted without review only if every check passes.
MATCH_ACCEPT = 90   # drug-list similarity (0-100) to accept a match
MATCH_SUGGEST = 75  # below this, no drug-list suggestion is shown at all
MIN_DET_CONF = 0.5
MIN_READ_CONF = 0.6
MIN_URDU_CONF = 0.7


# ---------------------------------------------------------------- boxes

@dataclass
class Box:
    cls: str
    box: tuple[float, float, float, float]   # x1, y1, x2, y2 in page pixels
    det_conf: float = 1.0                    # 1.0 for ground-truth boxes
    text: str | None = None                  # reader output (medicine, dosage_en)
    read_conf: float | None = None
    meanings: list[str] = field(default_factory=list)
    meaning_probs: dict[str, float] = field(default_factory=dict)

    @property
    def x1(self): return self.box[0]
    @property
    def y1(self): return self.box[1]
    @property
    def x2(self): return self.box[2]
    @property
    def y2(self): return self.box[3]
    @property
    def h(self): return self.box[3] - self.box[1]
    @property
    def cy(self): return (self.box[1] + self.box[3]) / 2


def crop(img: Image.Image, b: Box) -> Image.Image:
    x1, y1, x2, y2 = b.box
    return img.crop((max(0, int(x1) - CROP_PAD), max(0, int(y1) - CROP_PAD),
                     min(img.width, int(math.ceil(x2)) + CROP_PAD), min(img.height, int(math.ceil(y2)) + CROP_PAD)))


def prepare_page(img: Image.Image) -> tuple[Image.Image, float]:
    """Apply EXIF rotation, convert to RGB and scale so the longest side is at most MAX_SIDE."""
    img = ImageOps.exif_transpose(img).convert("RGB")
    scale = min(1.0, MAX_SIDE / max(img.size))
    if scale < 1.0:
        img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    return img, scale


# ---------------------------------------------------------------- ① detector

class Detector:
    def __init__(self, weights: Path, device: str, imgsz: int = 1024, conf: float = 0.25):
        from ultralytics import YOLO
        self.model = YOLO(str(weights))
        self.device, self.imgsz, self.conf = device, imgsz, conf

    def __call__(self, img: Image.Image) -> list[Box]:
        r = self.model.predict(img, imgsz=self.imgsz, conf=self.conf, iou=0.5, device=self.device,
                               verbose=False)[0]
        names = r.names
        return [Box(names[int(c)], tuple(float(v) for v in xyxy), float(p))
                for xyxy, c, p in zip(r.boxes.xyxy.tolist(), r.boxes.cls.tolist(), r.boxes.conf.tolist())]


# ---------------------------------------------------------------- ② readers

class TrOCRReader:
    """Fine-tuned (or pretrained) TrOCR. Confidence = average per-token probability of the output."""

    def __init__(self, model: str | Path, device: str, beams: int = 4, max_len: int = 48, batch: int = 16,
                 **generate_kwargs):
        from transformers import TrOCRProcessor, VisionEncoderDecoderModel
        from train_reader import MODEL_IDS, amp_dtype, configure_tokens
        model_id = MODEL_IDS.get(str(model), str(model))
        self.name = model_id
        self.device = torch.device(device)
        self.processor = TrOCRProcessor.from_pretrained(model_id)
        self.model = VisionEncoderDecoderModel.from_pretrained(model_id).to(self.device).eval()
        configure_tokens(self.model, self.processor.tokenizer, max_len, beams)
        self.beams, self.max_len, self.batch = beams, max_len, batch
        # Blocking repeated 4-grams removed every "1111111..." loop on the test doses (18 -> 0)
        # without changing exact accuracy; normal doses like "1+1+1" never repeat a 4-gram.
        generate_kwargs.setdefault("no_repeat_ngram_size", 4)
        self.generate_kwargs = {k: v for k, v in generate_kwargs.items() if v}
        self.dtype = amp_dtype(self.device)

    @torch.no_grad()
    def __call__(self, crops: list[Image.Image]) -> list[tuple[str, float]]:
        out: list[tuple[str, float]] = []
        pad = self.model.generation_config.pad_token_id
        for i in range(0, len(crops), self.batch):
            pv = self.processor(images=crops[i:i + self.batch], return_tensors="pt").pixel_values.to(self.device)
            with torch.autocast(self.device.type, dtype=self.dtype or torch.float32, enabled=self.dtype is not None):
                g = self.model.generate(pv, num_beams=self.beams, max_new_tokens=self.max_len, use_cache=True,
                                        output_scores=True, return_dict_in_generate=True, **self.generate_kwargs)
            if self.beams > 1:
                # Beam scores are already length-normalised log probabilities.
                conf = g.sequences_scores.float().exp().tolist()
            else:
                ts = self.model.compute_transition_scores(g.sequences, g.scores, normalize_logits=True).float()
                mask = g.sequences[:, 1:] != pad
                conf = ((ts * mask).sum(1) / mask.sum(1).clamp(min=1)).exp().tolist()
            texts = self.processor.batch_decode(g.sequences, skip_special_tokens=True)
            out += [(" ".join(t.lower().split()), min(1.0, c)) for t, c in zip(texts, conf)]
        return out


class TesseractReader:
    """Baseline: Tesseract 5 in single-line mode. Needs tesseract.exe installed (not a Python package)."""

    name = "tesseract"

    def __init__(self, exe: str | None = None):
        default = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
        self.exe = exe or (str(default) if default.exists() else "tesseract")

    def __call__(self, crops: list[Image.Image]) -> list[tuple[str, float]]:
        import io
        out = []
        for c in crops:
            buf = io.BytesIO()
            c.save(buf, format="PNG")
            r = subprocess.run([self.exe, "stdin", "stdout", "--psm", "7", "-l", "eng"],
                               input=buf.getvalue(), capture_output=True)
            out.append((" ".join(r.stdout.decode("utf-8", "ignore").lower().split()), 0.0))
        return out


# ---------------------------------------------------------------- ③ Urdu classifier

class UrduClassifier:
    def __init__(self, weights: Path, device: str):
        from torchvision import transforms
        from train_urdu import build_model
        ckpt = torch.load(weights, map_location="cpu")
        self.labels = ckpt["labels"]
        self.size = (ckpt["height"], ckpt["width"])
        self.threshold = ckpt.get("threshold", 0.5)
        self.device = torch.device(device)
        self.model = build_model(pretrained=False)
        self.model.load_state_dict(ckpt["state_dict"])
        self.model.to(self.device).eval()
        self.tf = transforms.Compose([transforms.ToTensor(), transforms.Normalize(ckpt["mean"], ckpt["std"])])

    @torch.no_grad()
    def __call__(self, crops: list[Image.Image]) -> list[dict[str, float]]:
        from train_urdu import letterbox
        if not crops:
            return []
        x = torch.stack([self.tf(letterbox(c.convert("RGB"), *self.size)) for c in crops]).to(self.device)
        probs = torch.sigmoid(self.model(x).float()).cpu().tolist()
        return [dict(zip(self.labels, p)) for p in probs]


# ---------------------------------------------------------------- drug list

class DrugList:
    def __init__(self, path: Path):
        with open(path, encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.names = [r["name"] for r in rows]
        self.display = {r["name"]: r.get("display") or r["name"] for r in rows}
        # Names seen in real prescriptions (BHCP) are preferred over the long DRAP lists (brands + generics).
        # Putting generics in the preferred tier too was measured and was no better (213 vs 216 of 610).
        self.common = [r["name"] for r in rows if r.get("source", "bhcp") in self.COMMON_SOURCES]

    COMMON_SOURCES = {"bhcp"}

    PREFER_COMMON = 10   # a prescription name wins unless the register name scores this much higher
    REGISTER_MIN = 90    # a register-only name (DRAP) is used only when nearly identical to the reading

    def match(self, name: str) -> tuple[str | None, float]:
        """Closest list name (normalised form) and its similarity 0-100, or (None, 0).

        With ~10,000 register brands, a reading that is already right but not listed (or a generic name,
        which the register lacks) almost always has some brand 75-85% similar. So register names must be
        near-identical, and names seen in real prescriptions are preferred.
        """
        if not name or not self.names:
            return None, 0.0
        if not self.common or len(self.common) == len(self.names):
            hit = process.extractOne(name, self.names, scorer=fuzz.ratio)
            return (hit[0], float(hit[1])) if hit else (None, 0.0)
        common = process.extractOne(name, self.common, scorer=fuzz.ratio)
        register = process.extractOne(name, self.names, scorer=fuzz.ratio)
        if register and register[1] >= self.REGISTER_MIN and (not common or register[1] > common[1] + self.PREFER_COMMON):
            return register[0], float(register[1])
        return (common[0], float(common[1])) if common else (None, 0.0)


# ---------------------------------------------------------------- English dose meanings

_EN_DOSE_RULES = [
    ("morning", r"\b(?:morning|breakfast|am)\b"),
    ("noon", r"\b(?:noon|afternoon|lunch)\b"),
    ("evening", r"\bevening\b"),
    ("night", r"\b(?:night|bed ?time|hs|h/s|pm)\b"),
    ("daily", r"\b(?:od|o\.d|daily|once a day|1 ?x ?1)\b"),
    ("after_meal", r"\b(?:after meals?|after food|pc|p/c)\b"),
    ("before_meal", r"\b(?:before meals?|before food|empty stomach|ac|a/c)\b"),
    ("continue", r"\b(?:cont|continue|contd)\b"),
    ("days", r"\b\d+\s*(?:days?|d)\b"),
    ("weeks_months", r"\b(?:weeks?|wks?|months?|m)\b"),
    ("as_needed", r"\b(?:sos|prn|when needed|if needed)\b"),
]
_FREQ = {"bd": ["morning", "night"], "bid": ["morning", "night"], "tds": ["morning", "noon", "night"],
         "tid": ["morning", "noon", "night"], "qid": ["morning", "noon", "evening", "night"]}
_SLOTS = re.compile(r"(?<![\d/])([\d½]+)\s*[+\-x×]\s*([\d½]+)(?:\s*[+\-x×]\s*([\d½]+))?(?![\d/])")


def english_dose_meanings(text: str) -> list[str]:
    """Same meaning vocabulary as the Urdu classifier, from an English dose such as '1+0+1 after meal'."""
    t = text.lower()
    found = {lab for lab, pat in _EN_DOSE_RULES if re.search(pat, t)}
    for word, labs in _FREQ.items():
        if re.search(rf"\b{word}\b", t):
            found.update(labs)
    m = _SLOTS.search(t)
    if m:   # "1+0+1" = morning / noon / night, "1+1" = morning / night
        parts = [p for p in m.groups() if p is not None]
        slots = ["morning", "noon", "night"] if len(parts) == 3 else ["morning", "night"]
        found.update(s for s, p in zip(slots, parts) if p not in ("0",))
        found.add("count")
    elif re.search(r"\d", t):
        found.add("count")
    return [lab for lab in URDU_LABELS if lab in found]


# ---------------------------------------------------------------- assembly

def link_doses(meds: list[Box], doses: list[Box], max_cost: float = 8.0) -> list[int | None]:
    """For each dose, the index of its medicine (or None).

    On BHCP training pages a dose is either on the same row as its medicine (beside it, either side)
    or below it: Urdu doses are most often on the line under the medicine name. So each dose goes to
    the medicine on its own row, otherwise the nearest medicine above it. Distances are measured in
    medicine-box heights so the rule works at any image size.
    """
    if not meds:
        return [None] * len(doses)
    unit = statistics.median(m.h for m in meds) or 1.0
    links: list[int | None] = []
    for d in doses:
        best, best_cost = None, max_cost
        for i, m in enumerate(meds):
            overlap = max(0.0, min(d.y2, m.y2) - max(d.y1, m.y1)) / max(1.0, min(d.h, m.h))
            hgap = max(0.0, max(m.x1, d.x1) - min(m.x2, d.x2)) / unit       # 0 if they overlap in x
            if overlap >= 0.3:                                              # same row
                cost = 0.5 * hgap
            elif m.cy < d.y1:                                               # medicine above the dose
                cost = 1.0 + max(0.0, d.y1 - m.y2) / unit + 0.5 * hgap
            else:
                continue
            if cost < best_cost:
                best, best_cost = i, cost
        links.append(best)
    return links


def reading_order(boxes: list[Box]) -> list[Box]:
    """Top-to-bottom, then left-to-right within a row."""
    if not boxes:
        return []
    unit = statistics.median(b.h for b in boxes) or 1.0
    return sorted(boxes, key=lambda b: (round(b.cy / unit), b.x1))


def _dose_json(d: Box) -> dict:
    out = {"lang": "ur" if d.cls == "dosage_ur" else "en", "box": [round(v) for v in d.box],
           "det_conf": round(d.det_conf, 3), "meanings": d.meanings}
    if d.cls == "dosage_ur":
        out["meaning_probs"] = {k: round(v, 3) for k, v in d.meaning_probs.items() if v >= 0.2}
        out["conf"] = round(urdu_conf(d.meaning_probs), 3) if d.meaning_probs else None
    else:
        out["text"] = d.text
        out["conf"] = None if d.read_conf is None else round(d.read_conf, 3)
    return out


def urdu_conf(probs: dict[str, float]) -> float:
    """How decided the classifier is: the least certain yes/no decision among the 12 meanings."""
    return min(max(p, 1 - p) for p in probs.values())


def assemble(boxes: list[Box], drugs: DrugList | None) -> dict:
    """Turn read boxes into medicine items with linked doses, drug-list matches and review flags."""
    meds = reading_order([b for b in boxes if b.cls == "medicine"])
    doses = [b for b in boxes if b.cls in ("dosage_en", "dosage_ur")]
    links = link_doses(meds, doses)

    items = []
    for i, m in enumerate(meds):
        name, strength = normalize_drug_name(m.text or "")
        match, score = drugs.match(name) if drugs else (None, 0.0)
        my_doses = [d for d, link in zip(doses, links) if link == i]
        reasons = []
        if m.det_conf < MIN_DET_CONF:
            reasons.append("unsure this is a medicine")
        if m.read_conf is not None and m.read_conf < MIN_READ_CONF:
            reasons.append("handwriting hard to read")
        if score < MATCH_ACCEPT:
            reasons.append("not in drug list" if score < MATCH_SUGGEST else "closest drug-list name is uncertain")
        if not my_doses:
            reasons.append("no dose found")
        for d in my_doses:
            if d.cls == "dosage_ur" and d.meaning_probs and urdu_conf(d.meaning_probs) < MIN_URDU_CONF:
                reasons.append("Urdu dose unclear")
            elif d.cls == "dosage_en" and d.read_conf is not None and d.read_conf < MIN_READ_CONF:
                reasons.append("dose hard to read")
            if not d.meanings:
                reasons.append("dose meaning not recognised")
        parts = [m.det_conf, m.read_conf if m.read_conf is not None else 1.0, score / 100 if match else 0.0]
        items.append({
            "medicine": {
                "text": m.text, "name": name, "strength": strength,
                "match": drugs.display.get(match, match) if drugs and match and score >= MATCH_SUGGEST else None,
                "match_name": match if score >= MATCH_SUGGEST else None,
                "match_score": round(score, 1),
                "box": [round(v) for v in m.box], "det_conf": round(m.det_conf, 3),
                "read_conf": None if m.read_conf is None else round(m.read_conf, 3),
            },
            "doses": [_dose_json(d) for d in my_doses],
            "schedule": sorted({lab for d in my_doses for lab in d.meanings}, key=URDU_LABELS.index),
            "confidence": round(min(parts), 3),
            "needs_review": bool(reasons),
            "reasons": list(dict.fromkeys(reasons)),
        })
    unlinked = [_dose_json(d) for d, link in zip(doses, links) if link is None]
    return {"items": items, "unlinked_doses": unlinked,
            "needs_review": not items or any(it["needs_review"] for it in items) or bool(unlinked)}


# ---------------------------------------------------------------- the whole pipeline

class RxPipeline:
    def __init__(self, detector: Detector | None, reader, urdu: UrduClassifier | None, drugs: DrugList | None):
        self.detector, self.reader, self.urdu, self.drugs = detector, reader, urdu, drugs

    @classmethod
    def load(cls, detector=DEFAULT_DETECTOR, reader=DEFAULT_READER, urdu=DEFAULT_URDU, drugs=None,
             device: str | None = None, beams: int = 4, need_detector: bool = True,
             **generate_kwargs) -> "RxPipeline":
        device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        drugs = Path(drugs) if drugs else (DEFAULT_DRUGS if DEFAULT_DRUGS.exists() else FALLBACK_DRUGS)
        rd = (TesseractReader() if str(reader) == "tesseract"
              else TrOCRReader(reader, device, beams=beams, **generate_kwargs))
        return cls(Detector(Path(detector), device) if need_detector else None, rd,
                   UrduClassifier(Path(urdu), device), DrugList(drugs) if drugs.exists() else None)

    def read_boxes(self, img: Image.Image, boxes: list[Box]) -> list[Box]:
        """Fill in text / meanings for boxes on an already prepared page."""
        en = [b for b in boxes if b.cls in ("medicine", "dosage_en")]
        for b, (text, conf) in zip(en, self.reader([crop(img, b) for b in en])):
            b.text, b.read_conf = text, (conf if not isinstance(self.reader, TesseractReader) else None)
            if b.cls == "dosage_en":
                b.meanings = english_dose_meanings(text)
        ur = [b for b in boxes if b.cls == "dosage_ur"]
        if self.urdu:
            for b, probs in zip(ur, self.urdu([crop(img, b) for b in ur])):
                b.meaning_probs = probs
                b.meanings = [lab for lab, p in probs.items() if p >= self.urdu.threshold]
        return boxes

    def read(self, image: Image.Image, boxes: list[Box] | None = None) -> dict:
        """Full pipeline. Pass `boxes` (in prepared-page pixels) to skip the detector."""
        img, scale = prepare_page(image)
        if boxes is None:
            if self.detector is None:
                raise ValueError("no detector loaded and no boxes given")
            boxes = self.detector(img)
        self.read_boxes(img, boxes)
        result = assemble(boxes, self.drugs)
        result["page_size"] = [img.width, img.height]
        result["scale"] = scale  # box coordinates are in the scaled page; divide by this for the original
        result["models"] = {"reader": self.reader.name}
        return result


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image", type=Path)
    ap.add_argument("--detector", type=Path, default=DEFAULT_DETECTOR)
    ap.add_argument("--reader", default=str(DEFAULT_READER), help="model folder, base, small or tesseract")
    ap.add_argument("--urdu", type=Path, default=DEFAULT_URDU)
    ap.add_argument("--drugs", type=Path, default=None)
    ap.add_argument("--device", default=None)
    args = ap.parse_args()
    rx = RxPipeline.load(args.detector, args.reader, args.urdu, args.drugs, args.device)
    print(json.dumps(rx.read(Image.open(args.image)), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
