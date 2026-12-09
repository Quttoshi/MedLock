"""Read a handwritten prescription page with the three trained models.

  page image
    -> ① detector       boxes: medicine, dosage_en, dosage_ur, numeric, text, strength
    -> ② TrOCR reader   text of every medicine, English dose, strength and number box; English boxes are
                        then classed by what they say ("1+0+1" is a dose, "500mg" a strength)
    -> ③ Urdu classifier meanings of every Urdu dose box (morning, night, after_meal, ...)
    -> assembly         each dose and strength linked to its medicine; names matched to the drug list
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

try:   # inside MedLock's backend this file sits in a package next to bhcp_common.py
    from .bhcp_common import DETECTOR_CLASSES, URDU_LABELS, clean_strength, english_kind, normalize_drug_name
except ImportError:
    from bhcp_common import DETECTOR_CLASSES, URDU_LABELS, clean_strength, english_kind, normalize_drug_name

# This file has no imports from the training scripts, so MedLock's backend carries an identical
# copy (backend/app/services/rx_ocr/). Keep the two in sync: copy this file there after changing it.

HERE = Path(__file__).resolve().parent
TROCR_IDS = {"base": "microsoft/trocr-base-handwritten", "small": "microsoft/trocr-small-handwritten"}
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
    text: str | None = None                  # reader output (medicine, dosage_en, strength)
    read_conf: float | None = None
    raw_text: str | None = None              # what the reader read, kept even when a number box is dropped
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

def _amp_dtype(device: torch.device):
    """bf16 where the GPU supports it natively, fp16 on older GPUs (e.g. T4), full precision on CPU."""
    if device.type != "cuda":
        return None
    try:
        native_bf16 = torch.cuda.is_bf16_supported(including_emulation=False)
    except TypeError:
        native_bf16 = torch.cuda.is_bf16_supported()
    return torch.bfloat16 if native_bf16 else torch.float16


def _first(*values):
    return next((v for v in values if v is not None), None)


def _configure_tokens(model, tokenizer, max_len: int, beams: int) -> None:
    """TrOCR starts decoding with token 2 (</s>, as in fairseq); take the checkpoint's own values first."""
    cfg, gen = model.config, model.generation_config
    cfg.decoder_start_token_id = _first(cfg.decoder_start_token_id, gen.decoder_start_token_id,
                                        cfg.decoder.decoder_start_token_id, tokenizer.eos_token_id)
    cfg.pad_token_id = _first(cfg.pad_token_id, gen.pad_token_id, cfg.decoder.pad_token_id, tokenizer.pad_token_id)
    cfg.eos_token_id = _first(cfg.eos_token_id, gen.eos_token_id, cfg.decoder.eos_token_id, tokenizer.eos_token_id)
    gen.decoder_start_token_id, gen.pad_token_id, gen.eos_token_id = (
        cfg.decoder_start_token_id, cfg.pad_token_id, cfg.eos_token_id)
    gen.max_new_tokens, gen.num_beams = max_len, beams


class TrOCRReader:
    """Fine-tuned (or pretrained) TrOCR. Confidence = average per-token probability of the output."""

    def __init__(self, model: str | Path, device: str, beams: int = 4, max_len: int = 48, batch: int = 16,
                 **generate_kwargs):
        from transformers import TrOCRProcessor, VisionEncoderDecoderModel
        model_id = TROCR_IDS.get(str(model), str(model))
        self.name = model_id
        self.device = torch.device(device)
        self.processor = TrOCRProcessor.from_pretrained(model_id)
        self.model = VisionEncoderDecoderModel.from_pretrained(model_id).to(self.device).eval()
        _configure_tokens(self.model, self.processor.tokenizer, max_len, beams)
        self.beams, self.max_len, self.batch = beams, max_len, batch
        # Blocking repeated 4-grams removed every "1111111..." loop on the test doses (18 -> 0)
        # without changing exact accuracy; normal doses like "1+1+1" never repeat a 4-gram.
        generate_kwargs.setdefault("no_repeat_ngram_size", 4)
        self.generate_kwargs = {k: v for k, v in generate_kwargs.items() if v}
        self.dtype = _amp_dtype(self.device)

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

def _letterbox(img: Image.Image, height: int, width: int) -> Image.Image:
    """Resize keeping the aspect ratio, then pad with white (same as training)."""
    img = ImageOps.contain(img, (width, height))
    canvas = Image.new("RGB", (width, height), (255, 255, 255))
    canvas.paste(img, ((width - img.width) // 2, (height - img.height) // 2))
    return canvas


class UrduClassifier:
    """EfficientNet-B0 with one yes/no output per meaning (multi-label)."""

    def __init__(self, weights: Path, device: str):
        from torch import nn
        from torchvision import models, transforms
        ckpt = torch.load(weights, map_location="cpu")
        self.labels = ckpt["labels"]
        self.size = (ckpt["height"], ckpt["width"])
        self.threshold = ckpt.get("threshold", 0.5)
        self.device = torch.device(device)
        self.model = models.efficientnet_b0(weights=None)
        self.model.classifier[1] = nn.Linear(self.model.classifier[1].in_features, len(self.labels))
        self.model.load_state_dict(ckpt["state_dict"])
        self.model.to(self.device).eval()
        self.tf = transforms.Compose([transforms.ToTensor(), transforms.Normalize(ckpt["mean"], ckpt["std"])])

    @torch.no_grad()
    def __call__(self, crops: list[Image.Image]) -> list[dict[str, float]]:
        if not crops:
            return []
        x = torch.stack([self.tf(_letterbox(c.convert("RGB"), *self.size)) for c in crops]).to(self.device)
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
        self._known = set(self.names)

    COMMON_SOURCES = {"bhcp"}

    def add(self, name: str, display: str | None = None) -> bool:
        """Add a name a doctor confirmed (MedLock learns from verified prescriptions). It joins the
        preferred tier, like names seen in BHCP prescriptions. Returns False if it was already listed."""
        if not name or name in self._known:
            return False
        self._known.add(name)
        self.display = {**self.display, name: display or name}
        # New lists are swapped in whole, so a page being read at the same time sees either list.
        self.names = self.names + [name]
        self.common = self.common + [name]
        return True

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

    def best_match(self, name: str) -> tuple[str | None, float, str]:
        """match() with two fixes for how names are written and read. Returns (match, score, name),
        where name is the reading as cleaned (it may have lost a repeated ending).

        - The reader sometimes repeats the end of a short word ("ventexex", "softin od od"). The
          shortened reading is used only if it matches the list better, so a real name that ends in a
          repeated chunk ("atenolol", "propranolol") is left alone.
        - A release suffix (OD, SR, XR, ...) with no exact entry falls back to the plain name and keeps
          the suffix: "softin od" -> "softin od" via "softin". An exact entry ("septran ds") still wins.
        """
        match, score = self.match(name)
        short = drop_repeated_ending(name)
        if short != name:
            m2, s2 = self.match(short)
            if s2 > score:
                match, score, name = m2, s2, short
        words = name.split()
        if score < MATCH_ACCEPT and len(words) >= 2 and words[-1] in RELEASE_SUFFIXES:
            base, base_score = self.match(" ".join(words[:-1]))
            if base and base_score > score:
                match, score = f"{base} {words[-1]}", base_score
                if match not in self.display:
                    self.display = {**self.display, match: f"{self.display.get(base, base)} {words[-1].upper()}"}
        return match, score, name


RELEASE_SUFFIXES = {"od", "sr", "xr", "er", "cr", "xl", "la", "mr", "ds", "cd"}

# Words from the history / examination notes that the detector sometimes takes for a medicine name.
CLINICAL_WORDS = {
    "seizure", "seizures", "fever", "cough", "headache", "vomiting", "diarrhea", "diarrhoea", "history",
    "diagnosis", "complaint", "complaints", "symptoms", "examination", "investigation", "investigations",
    "follow", "review", "advice", "allergy", "allergies", "weight", "height", "temperature", "frequency",
    "regression", "behaviour", "behavior", "speech", "walking", "milestones", "development", "performance",
    "school", "weakness", "swelling", "nausea", "constipation", "infection", "appetite",
}


def not_a_medicine(text: str | None, drugs: "DrugList | None") -> str | None:
    """Why a box the detector called a medicine is not one, or None if it may well be.

    'amount': no name left once strengths and amounts are removed ("7ml", "5").
    'word':   it starts with a history word ("seizure frequency", read as "seizx") and is not close
              to any listed medicine. Only the first word counts, so "panadol for fever" stays.
    """
    name = normalize_drug_name(text or "")[0]
    if sum(c.isalpha() for c in name) < 2:
        return "amount"
    if drugs and drugs.best_match(name)[1] >= MATCH_SUGGEST:
        return None
    first = name.split()[0]
    if len(first) >= 4:
        for w in CLINICAL_WORDS:
            if len(first) <= len(w) + 1 and (
                    fuzz.ratio(first, w) >= 80
                    or (len(first) >= 0.6 * len(w) and fuzz.ratio(first, w[:len(first)]) >= 80)):
                return "word"
    return None


def drop_repeated_ending(name: str) -> str:
    """'softin od od' -> 'softin od', 'ventexex' -> 'ventex'; other names unchanged."""
    words = name.split()
    if len(words) >= 2 and words[-1] == words[-2]:
        return " ".join(words[:-1])
    if not words:
        return name
    last = words[-1]
    for k in range(2, len(last) // 2 + 1):
        chunk = last[-k:]
        if chunk == last[-2 * k:-k] and sum(c.isalpha() for c in chunk) >= 2 and len(last) - k >= 3:
            return " ".join(words[:-1] + [last[:-k]])
    return name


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


def repair_plus_signs(text: str) -> str:
    """'11111' -> '1+1+1', '111' -> '1+1'.

    The reader squeezes each crop into a square, so in a wide "1+1+1" the thin bar of each '+' mostly
    disappears and the upright stroke is read as another '1' (on the test doses, 0 of 96 such doses
    were read with their '+' signs). A reading made only of 1-like strokes is therefore taken as
    that many slots: five strokes are "1+1+1", three are "1+1". Other readings are unchanged.
    """
    s = re.sub(r"\s", "", text or "")
    if s and re.fullmatch(r"[1l|!i+]+", s):
        if len(s) == 5:
            return "1+1+1"
        if len(s) == 3:
            return "1+1"
    return text


def english_dose_meanings(text: str) -> list[str]:
    """Same meaning vocabulary as the Urdu classifier, from an English dose such as '1+0+1 after meal'."""
    # The reader often drops the dash in "1-OD" / "1-HS": "1od" means the same as "1 od".
    t = re.sub(r"([\d½])([a-z])", r"\1 \2", text.lower())
    found = {lab for lab, pat in _EN_DOSE_RULES if re.search(pat, t)}
    for word, labs in _FREQ.items():
        if re.search(rf"\b{word}\b", t):
            found.update(labs)
    # "7ml + 7ml + 7ml" is read like "7+7+7": the unit does not change which times of day are meant.
    m = _SLOTS.search(re.sub(r"([\d½])\s*(?:ml|cc|tsp|tabs?|caps?)\b", r"\1", t))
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


def link_strengths(meds: list[Box], strengths: list[Box], max_gap: float = 6.0) -> list[int | None]:
    """For each strength box ("(500mg)"), the medicine on the same row that it follows, or None."""
    if not meds:
        return [None] * len(strengths)
    unit = statistics.median(m.h for m in meds) or 1.0
    links: list[int | None] = []
    for s in strengths:
        best, best_gap = None, max_gap
        for i, m in enumerate(meds):
            overlap = max(0.0, min(s.y2, m.y2) - max(s.y1, m.y1)) / max(1.0, min(s.h, m.h))
            if overlap < 0.3 or s.x2 <= m.x1:           # another row, or left of the name
                continue
            gap = max(0.0, s.x1 - m.x2) / unit
            if gap < best_gap:
                best, best_gap = i, gap
        links.append(best)
    return links


def english_class(cls: str, text: str) -> str:
    """Class an English box by what it says: '1+0+1' is a dose and '500mg' a strength, whatever the
    detector called it (the training labels mixed these up). Other boxes keep their class."""
    kind = english_kind(text or "")
    if kind == "dose":
        return "dosage_en"
    if kind == "strength":
        return "strength"
    return cls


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
    strengths = sorted((b for b in boxes if b.cls == "strength"), key=lambda b: b.x1)
    strength_links = link_strengths(meds, strengths)

    items = []
    for i, m in enumerate(meds):
        name, strength = normalize_drug_name(m.text or "")
        strength_box = None
        if not strength:   # written beside the name, e.g. "Amoxil (500mg)"
            for s, link in zip(strengths, strength_links):
                if link == i and clean_strength(s.text or ""):
                    strength, strength_box = clean_strength(s.text), s
                    break
        match, score, name = drugs.best_match(name) if drugs else (None, 0.0, name)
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
                "strength_box": [round(v) for v in strength_box.box] if strength_box else None,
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
        self.text_box_min_conf: float | None = None   # None: "text" boxes are not read (see read_boxes)
        self.repair_plus = True                        # see repair_plus_signs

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

    def read_boxes(self, img: Image.Image, boxes: list[Box], reclassify: bool = True) -> list[Box]:
        """Fill in text / meanings for boxes on an already prepared page.

        With `reclassify`, number boxes are read too, and every English box except medicine names is
        classed by its text (see english_class). Numbers that are neither a dose nor a strength are
        not kept. A "medicine" that reads as an amount ("7ml") or a history word ("seizure") is not
        kept as a medicine either (see not_a_medicine).

        With `text_box_min_conf` set, "text" boxes are read too: the detector labels about a quarter
        of English doses as text. One becomes a dose (or strength) if it reads like one and the reader
        is at least that sure of the reading; the rest stay text and their reading is dropped.
        """
        read_text = reclassify and self.text_box_min_conf is not None
        readable = ({"medicine", "dosage_en", "strength"} | ({"numeric"} if reclassify else set())
                    | ({"text"} if read_text else set()))
        en = [b for b in boxes if b.cls in readable]
        for b, (text, conf) in zip(en, self.reader([crop(img, b) for b in en])):
            b.raw_text = text
            if self.repair_plus and b.cls != "medicine":
                text = repair_plus_signs(text)
            b.text = text
            b.read_conf = conf if not isinstance(self.reader, TesseractReader) else None
            if reclassify and b.cls == "text":
                cls = english_class("text", text)
                if b.read_conf is None or b.read_conf >= self.text_box_min_conf:
                    b.cls = cls
            elif reclassify and b.cls != "medicine":
                b.cls = english_class(b.cls, text)
            elif reclassify:
                why = not_a_medicine(text, self.drugs)
                if why == "amount":
                    b.cls = english_class("numeric", text)
                elif why == "word":
                    b.cls = "text"
            if b.cls in ("numeric", "text"):
                b.text, b.read_conf = None, None
            elif b.cls == "dosage_en":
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
