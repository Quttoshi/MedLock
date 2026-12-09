"""Turn BHCP-DOC into training data for the three prescription OCR models.

Reads the zip directly (path from --zip or the BHCP_ZIP environment variable) and writes:

  data/split.json                          doctor -> train / val / test
  data/yolo/images|labels/<split>/         ① detector: masked pages + YOLO labels, data.yaml
  data/crops_en/<split>/ + labels.csv      ② English reader: medicine and English dose crops with text,
                                             plus English diagnosis/symptom crops (kind medical_text)
  data/crops_ur/<split>/ + labels.csv      ③ Urdu classifier: Urdu dose crops with meaning labels
  data/pages/<split>.jsonl                 page-level ground truth for evaluate.py
  data/preview/                            10 masked pages with boxes drawn, for checking by eye
  data/stats.json                          counts

Personal Information boxes are painted over before anything is saved, and their text is
never written or printed. Numeric and free-text boxes keep their class but not their text, except
Numeric boxes that hold an English dose ("1+0+1") or strength ("500mg"): those become dosage_en /
strength boxes with their text (v2 labels; phone numbers, IDs and dates never qualify).

BHCP-DOC: academic, non-commercial use only; cite Bukhari et al., ICPR 2026; no redistribution.
Keep `data/` out of git and off cloud storage.

Usage:
  python prepare_bhcp.py --zip D:/BHCP-DOC.zip
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import random
import re
import shutil
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from bhcp_common import (
    DETECTOR_CLASSES, PERSONAL, URDU_LABELS, Page, Region, load_pages, numeric_field_of, region_class, script_of,
    urdu_meanings,
)

HERE = Path(__file__).resolve().parent
SPLITS = ("train", "val", "test")
YOLO_MAX_SIDE = 2048      # detector trains at ~1024, so 2048 keeps detail and saves space
CROP_PAD = 4              # pixels around each crop
MIN_BOX = 6               # boxes smaller than this (pixels) are dropped
JPEG_QUALITY = 95
MEDICAL_TEXT_FIELDS = {"Dignostic", "Symptoms"}   # cropped for the reader as extra handwriting
LONG_NUMBER = re.compile(r"\d[\d\s-]{4,}\d")      # phone / registration numbers: never cropped
OUTPUT_DIRS = ("yolo", "crops_en", "crops_ur", "pages", "preview")
PREVIEW_COLOURS = {
    "medicine": (220, 40, 40), "dosage_en": (30, 110, 230), "dosage_ur": (20, 160, 60),
    "numeric": (230, 140, 0), "text": (120, 120, 120), "strength": (0, 170, 170), "masked": (200, 0, 200),
}


# ---------------------------------------------------------------- split

def split_doctors(pages_per_doctor: dict[str, int], seed: int,
                  ratios: tuple[float, float, float] = (0.7, 0.1, 0.2)) -> dict[str, str]:
    """Assign whole doctors to splits so that each split gets about its share of *pages*.

    Doctors are taken in a seeded random order; each goes to the split that is furthest
    below its target. No doctor is ever in two splits.
    """
    docs = sorted(pages_per_doctor)
    random.Random(seed).shuffle(docs)
    total = sum(pages_per_doctor.values())
    target = {s: r * total for s, r in zip(SPLITS, ratios)}
    have = dict.fromkeys(SPLITS, 0)
    assignment = {}
    for d in docs:
        s = min(SPLITS, key=lambda k: have[k] / target[k])
        assignment[d] = s
        have[s] += pages_per_doctor[d]
    return assignment


# ---------------------------------------------------------------- image handling

def open_page_image(zf: zipfile.ZipFile, page: Page, stats: Counter) -> Image.Image:
    """Open the page in the orientation the annotator saw.

    VIA ran in a browser, which applies EXIF rotation. If the EXIF-rotated size disagrees
    with the boxes but the raw size fits them, the raw orientation is used instead.
    """
    raw = Image.open(io.BytesIO(zf.read(page.member)))
    raw.load()
    oriented = ImageOps.exif_transpose(raw)
    if oriented.size == raw.size:
        stats["orientation_unchanged"] += 1
        return oriented.convert("RGB")
    max_x = max((r.x + r.w for r in page.regions), default=0)
    max_y = max((r.y + r.h for r in page.regions), default=0)

    def fits(size):
        return max_x <= size[0] * 1.02 + 2 and max_y <= size[1] * 1.02 + 2

    if fits(oriented.size) or not fits(raw.size):
        stats["orientation_exif_rotated"] += 1
        if fits(raw.size):
            # The boxes fit either way, so only the preview can confirm the choice.
            stats["orientation_exif_rotated_unconfirmed"] += 1
        page.rotated = True
        return oriented.convert("RGB")
    stats["orientation_raw_kept"] += 1
    return raw.convert("RGB")


def clip_box(r: Region, width: int, height: int, stats: Counter) -> tuple[int, int, int, int] | None:
    x1, y1 = max(0.0, r.x), max(0.0, r.y)
    x2, y2 = min(float(width), r.x + r.w), min(float(height), r.y + r.h)
    if (x1, y1, x2, y2) != (r.x, r.y, r.x + r.w, r.y + r.h):
        stats["boxes_clipped"] += 1
    if x2 - x1 < MIN_BOX or y2 - y1 < MIN_BOX:
        stats["boxes_too_small_or_outside"] += 1
        return None
    return round(x1), round(y1), round(x2), round(y2)


def paper_colour(arr: np.ndarray, box: tuple[int, int, int, int], ring: int = 12) -> np.ndarray:
    """Median colour of a thin ring just outside the box (the local paper colour)."""
    h, w, _ = arr.shape
    x1, y1, x2, y2 = box
    X1, Y1, X2, Y2 = max(0, x1 - ring), max(0, y1 - ring), min(w, x2 + ring), min(h, y2 + ring)
    strips = [arr[Y1:y1, X1:X2], arr[y2:Y2, X1:X2], arr[y1:y2, X1:x1], arr[y1:y2, x2:X2]]
    pixels = np.concatenate([s.reshape(-1, 3) for s in strips if s.size])
    if not len(pixels):
        pixels = arr.reshape(-1, 3)
    return np.median(pixels, axis=0).astype(np.uint8)


def mask_personal(arr: np.ndarray, boxes: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
    """Paint each Personal Information box (with padding) in the paper colour. Returns the painted boxes."""
    h, w, _ = arr.shape
    painted = []
    for x1, y1, x2, y2 in boxes:
        px, py = 6 + round(0.03 * (x2 - x1)), 6 + round(0.10 * (y2 - y1))
        box = (max(0, x1 - px), max(0, y1 - py), min(w, x2 + px), min(h, y2 + py))
        arr[box[1]:box[3], box[0]:box[2]] = paper_colour(arr, box)
        painted.append(box)
    return painted


def save_crop(img: Image.Image, box: tuple[int, int, int, int], path: Path) -> None:
    x1, y1, x2, y2 = box
    w, h = img.size
    crop = img.crop((max(0, x1 - CROP_PAD), max(0, y1 - CROP_PAD), min(w, x2 + CROP_PAD), min(h, y2 + CROP_PAD)))
    crop.save(path, quality=JPEG_QUALITY)


def draw_preview(img: Image.Image, boxes: list[tuple[str, tuple]], path: Path) -> None:
    preview = img.copy()
    draw = ImageDraw.Draw(preview)
    width = max(2, round(max(img.size) / 600))
    for cls, (x1, y1, x2, y2) in boxes:
        colour = PREVIEW_COLOURS[cls]
        draw.rectangle((x1, y1, x2, y2), outline=colour, width=width * (2 if cls == "masked" else 1))
        draw.text((x1 + 2, max(0, y1 - 12)), "MASKED" if cls == "masked" else cls, fill=colour)
    preview.save(path, quality=85)


# ---------------------------------------------------------------- main

def prepare(zip_path: str, out: Path, seed: int, n_preview: int) -> dict:
    pages, load_stats = load_pages(zip_path)
    stats: Counter = Counter()

    # Some patient names were labelled as Medicine Name. A "medicine" whose text also appears
    # in a Personal Information box, and which fewer than 3 doctors use, is treated as personal.
    personal_texts = {r.fields[PERSONAL].strip().lower() for p in pages for r in p.regions if r.is_personal}
    medicine_doctors: dict[str, set] = defaultdict(set)
    for p in pages:
        for r in p.regions:
            if not r.is_personal and "Medicine Name" in r.fields:
                medicine_doctors[r.fields["Medicine Name"].strip().lower()].add(p.doctor)

    def looks_personal(r: Region) -> bool:
        if r.is_personal:
            return True
        name = r.fields.get("Medicine Name", "").strip().lower()
        return bool(name) and name in personal_texts and len(medicine_doctors[name]) < 3
    class_counts: dict[str, Counter] = {s: Counter() for s in SPLITS}
    urdu_counts: dict[str, Counter] = {s: Counter() for s in SPLITS}

    # Pages with nothing usable (no non-personal content box) are left out entirely.
    usable = [p for p in pages if any(not r.is_personal and region_class(r) for r in p.regions)]
    stats["pages_without_usable_boxes"] = len(pages) - len(usable)
    doctor_split = split_doctors(Counter(p.doctor for p in usable), seed)

    for d in OUTPUT_DIRS:
        for s in SPLITS:
            if d in ("yolo",):
                (out / d / "images" / s).mkdir(parents=True, exist_ok=True)
                (out / d / "labels" / s).mkdir(parents=True, exist_ok=True)
            elif d in ("crops_en", "crops_ur"):
                (out / d / s).mkdir(parents=True, exist_ok=True)
    (out / "pages").mkdir(parents=True, exist_ok=True)
    (out / "preview").mkdir(parents=True, exist_ok=True)

    rng = random.Random(seed)
    with_personal = [p.filename for p in usable if any(r.is_personal for r in p.regions)]
    preview_names = set(rng.sample(with_personal, min(len(with_personal), max(0, n_preview - 3))))
    others = [p.filename for p in usable if p.filename not in preview_names]
    preview_names |= set(rng.sample(others, min(len(others), n_preview - len(preview_names))))

    en_rows: list[dict] = []
    ur_rows: list[dict] = []
    page_files = {s: open(out / "pages" / f"{s}.jsonl", "w", encoding="utf-8") for s in SPLITS}
    zf = zipfile.ZipFile(zip_path)

    try:
        for i, page in enumerate(usable, 1):
            split = doctor_split[page.doctor]
            stem = Path(page.filename).stem
            img = open_page_image(zf, page, stats)
            W, H = img.size

            # 1. Classify and clip every box.
            personal, content = [], []
            for r in page.regions:
                if looks_personal(r):
                    box = clip_box(r, W, H, stats)
                    if box:
                        personal.append(box)
                    stats["regions_personal" if r.is_personal else "medicine_boxes_treated_as_personal"] += 1
                    continue
                cls = region_class(r)
                if cls is None:
                    stats["regions_empty"] += 1
                    continue
                box = clip_box(r, W, H, stats)
                if box:
                    content.append((cls, box, r))
                    source = next(f for f in ("Medicine Name", "Dosage", "Numeric Data") if f in r.fields) \
                        if set(r.fields) & {"Medicine Name", "Dosage", "Numeric Data"} else None
                    if source == "Numeric Data" and cls != "numeric":
                        stats[f"relabelled_numeric_to_{cls}"] += 1
                    elif source == "Dosage" and cls in ("strength", "text"):
                        stats[f"relabelled_dosage_to_{cls}"] += 1
            if any(r.is_ambiguous and not r.is_personal for r in page.regions):
                stats["regions_ambiguous"] += sum(r.is_ambiguous and not r.is_personal for r in page.regions)

            # 2. Mask personal information on the full-resolution page.
            arr = np.array(img)
            painted = mask_personal(arr, personal)
            img = Image.fromarray(arr)
            stats["boxes_masked"] += len(painted)

            # 3. Crops for the readers (from the masked page; ambiguous boxes are skipped).
            for j, (cls, box, r) in enumerate(content):
                if r.is_ambiguous:
                    continue
                if cls in ("medicine", "dosage_en", "strength"):
                    field = "Medicine Name" if cls == "medicine" else numeric_field_of(r, cls)
                    text = r.fields[field]
                    # Numbers carry no script; the Language attribute only decides for Dosage boxes.
                    if script_of(text, r.language if field != "Numeric Data" else None) != "en":
                        stats["medicine_boxes_in_urdu_script"] += 1
                        continue
                    if field == "Numeric Data" and (LONG_NUMBER.search(text) or text.strip().lower() in personal_texts):
                        stats["numeric_skipped_as_personal"] += 1
                        continue
                    rel = f"crops_en/{split}/{stem}_{j:03d}.jpg"
                    save_crop(img, box, out / rel)
                    en_rows.append({"path": rel, "text": text, "kind": cls, "split": split,
                                    "doctor": page.doctor, "page": stem})
                elif cls == "text" and set(r.fields) & MEDICAL_TEXT_FIELDS:
                    # Diagnosis / symptoms words: extra handwriting for the reader. Free "Text" and
                    # "Numeric Data" boxes are never cropped (they can hold names, phones, IDs).
                    text = r.fields[next(f for f in ("Dignostic", "Symptoms") if f in r.fields)]
                    if script_of(text, r.language) != "en":
                        continue
                    if text.strip().lower() in personal_texts or LONG_NUMBER.search(text):
                        stats["medical_text_skipped_as_personal"] += 1
                        continue
                    rel = f"crops_en/{split}/{stem}_{j:03d}.jpg"
                    save_crop(img, box, out / rel)
                    en_rows.append({"path": rel, "text": text, "kind": "medical_text", "split": split,
                                    "doctor": page.doctor, "page": stem})
                elif cls == "dosage_ur":
                    text = r.fields["Dosage"]
                    meanings = urdu_meanings(text)
                    rel = f"crops_ur/{split}/{stem}_{j:03d}.jpg"
                    save_crop(img, box, out / rel)
                    row = {"path": rel, "text": text, "split": split, "doctor": page.doctor, "page": stem,
                           **{lab: int(lab in meanings) for lab in URDU_LABELS}, "other": int(not meanings)}
                    ur_rows.append(row)
                    urdu_counts[split].update(meanings or ["other"])

            # 4. Detector image (resized) and labels.
            scale = min(1.0, YOLO_MAX_SIDE / max(W, H))
            small = img if scale == 1.0 else img.resize((round(W * scale), round(H * scale)), Image.LANCZOS)
            img_rel = f"yolo/images/{split}/{stem}.jpg"
            small.save(out / img_rel, quality=JPEG_QUALITY)
            lines, page_regions = [], []
            for cls, (x1, y1, x2, y2), r in content:
                class_counts[split][cls] += 1
                lines.append(f"{DETECTOR_CLASSES.index(cls)} {(x1 + x2) / 2 / W:.6f} {(y1 + y2) / 2 / H:.6f} "
                             f"{(x2 - x1) / W:.6f} {(y2 - y1) / H:.6f}")
                entry = {"cls": cls, "box": [round(v * scale) for v in (x1, y1, x2, y2)]}
                if cls == "medicine":
                    entry["text"] = r.fields["Medicine Name"]
                elif cls == "dosage_ur":
                    entry["text"] = r.fields["Dosage"]
                    entry["meanings"] = urdu_meanings(entry["text"])
                elif cls in ("dosage_en", "strength"):
                    text = r.fields[numeric_field_of(r, cls)]
                    if not LONG_NUMBER.search(text):
                        entry["text"] = text
                if r.is_ambiguous:
                    entry["ambiguous"] = True
                page_regions.append(entry)
            for box in painted:
                page_regions.append({"cls": "masked", "box": [round(v * scale) for v in box]})
            (out / "yolo" / "labels" / split / f"{stem}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
            page_files[split].write(json.dumps({
                "page": stem, "doctor": page.doctor, "split": split, "image": img_rel,
                "width": small.width, "height": small.height, "regions": page_regions,
            }, ensure_ascii=False) + "\n")

            # Every chosen preview page, plus the first 3 EXIF-rotated pages so their alignment gets checked.
            rotated_preview = page.rotated and stats["preview_rotated"] < 3
            if rotated_preview:
                stats["preview_rotated"] += 1
            if page.filename in preview_names or rotated_preview:
                draw_preview(small, [(e["cls"], e["box"]) for e in page_regions], out / "preview" / f"{stem}.jpg")
            stats[f"pages_{split}"] += 1
            if i % 100 == 0:
                print(f"  {i}/{len(usable)} pages")
    finally:
        for f in page_files.values():
            f.close()

    # CSVs and split file.
    en_fields = ["path", "text", "kind", "split", "doctor", "page"]
    with open(out / "crops_en" / "labels.csv", "w", encoding="utf-8", newline="") as f:
        csv.DictWriter(f, en_fields).writeheader()
        csv.DictWriter(f, en_fields).writerows(en_rows)
    ur_fields = ["path", "text", "split", "doctor", "page", *URDU_LABELS, "other"]
    with open(out / "crops_ur" / "labels.csv", "w", encoding="utf-8", newline="") as f:
        csv.DictWriter(f, ur_fields).writeheader()
        csv.DictWriter(f, ur_fields).writerows(ur_rows)
    (out / "split.json").write_text(json.dumps(doctor_split, indent=1, sort_keys=True), encoding="utf-8")
    (out / "yolo" / "data.yaml").write_text(
        "# BHCP-DOC detector data (paths relative to this file's folder)\n"
        "train: images/train\nval: images/val\ntest: images/test\n"
        f"names: {json.dumps(dict(enumerate(DETECTOR_CLASSES)))}\n", encoding="utf-8")

    # Checks.
    by_split = defaultdict(set)
    for d, s in doctor_split.items():
        by_split[s].add(d)
    for a in SPLITS:
        for b in SPLITS:
            if a < b:
                assert not by_split[a] & by_split[b], f"doctor in both {a} and {b}"
    for row in en_rows + ur_rows:
        assert doctor_split[row["doctor"]] == row["split"]

    en_kinds = {s: Counter(r["kind"] for r in en_rows if r["split"] == s) for s in SPLITS}
    total_ur = sum(1 for _ in ur_rows)
    covered = sum(1 for r in ur_rows if not r["other"])
    summary = {
        "load": load_stats,
        "seed": seed,
        "doctors": {s: len(by_split[s]) for s in SPLITS},
        "pages": {s: stats[f"pages_{s}"] for s in SPLITS},
        "detector_boxes": {s: dict(class_counts[s]) for s in SPLITS},
        "english_crops": {s: dict(en_kinds[s]) for s in SPLITS},
        "urdu_crops": {s: sum(1 for r in ur_rows if r["split"] == s) for s in SPLITS},
        "urdu_meanings": {s: dict(urdu_counts[s]) for s in SPLITS},
        "urdu_meaning_coverage": round(covered / total_ur, 4) if total_ur else None,
        "other": {k: v for k, v in stats.items() if not k.startswith("pages_")},
    }
    (out / "stats.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zip", default=os.environ.get("BHCP_ZIP"), help="path to BHCP-DOC.zip (default: $BHCP_ZIP)")
    ap.add_argument("--out", type=Path, default=HERE / "data")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--preview", type=int, default=10, help="number of preview pages")
    ap.add_argument("--overwrite", action="store_true", help="replace earlier output in --out")
    args = ap.parse_args()

    if not args.zip or not Path(args.zip).is_file():
        sys.exit("Give the dataset with --zip or the BHCP_ZIP environment variable.")
    existing = [d for d in OUTPUT_DIRS if (args.out / d).exists()]
    if existing and not args.overwrite:
        sys.exit(f"{args.out} already has {existing}. Re-run with --overwrite to replace them.")
    for d in existing:
        shutil.rmtree(args.out / d)

    print(f"Preparing BHCP-DOC from {args.zip} into {args.out}")
    s = prepare(args.zip, args.out, args.seed, args.preview)
    print(json.dumps({k: s[k] for k in ("doctors", "pages", "detector_boxes", "english_crops", "urdu_crops",
                                        "urdu_meaning_coverage", "other")}, indent=1))
    print(f"Done. Check the masked previews in {args.out / 'preview'}")


if __name__ == "__main__":
    main()
