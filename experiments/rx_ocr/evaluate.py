"""Measure the whole prescription pipeline on pages from doctors it has never seen.

Two settings:
  --boxes gt        use the annotated boxes: measures reading + drug matching only
  --boxes detector  run the detector too: the real end-to-end result MedLock would show

Readers to compare (--reader): tesseract (baseline), small / base (pretrained TrOCR, no fine-tuning),
or a fine-tuned model folder such as models/reader_base/best.

What is measured (text compared lowercased):
  medicine  name_correct    final name (drug-list match, else what was read) equals the true name
            read_correct    the raw reading, normalised, equals the true name
            CER             character error rate of the raw reading
            recall / precision of correct medicines per page (detector mode counts missed and extra boxes)
            split by whether the true name is in the drug list
            review          how often the pipeline asks for review, and how accurate the medicines it
                            accepts without review are (the number that matters for safety)
  dose_en   CER / exact of English doses
  dose_ur   exact-set accuracy and F1 of Urdu dose meanings
  detection per-class precision / recall at IoU 0.5 (detector mode)

The drug list defaults to data/drug_names.csv, built from TRAIN doctors only, so test names cannot
leak into the score. (MedLock itself ships drug_names_all.csv.)

Writes results/eval_<tag>.json (numbers only) and results/examples/<tag>.jsonl (per-page outputs,
not committed).

Usage:
  python evaluate.py --boxes gt --reader tesseract --tag tesseract_gt
  python evaluate.py --boxes gt --reader base --tag trocr_pretrained_gt
  python evaluate.py --boxes gt --reader models/reader_base/best --tag trocr_ft_gt
  python evaluate.py --boxes detector --reader models/reader_base/best --tag pipeline
  python evaluate.py ... --limit 5 --device cpu      # quick check
"""
from __future__ import annotations

import argparse
import json
import time
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image
from rapidfuzz.distance import Levenshtein

from bhcp_common import DETECTOR_CLASSES, URDU_LABELS, normalize_drug_name
from rx_pipeline import MATCH_SUGGEST, Box, DrugList, RxPipeline, assemble

HERE = Path(__file__).resolve().parent


def norm(t: str) -> str:
    return " ".join(t.lower().split())


def iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def align(gt: list[dict], pred: list[Box], thr: float) -> list[tuple[int, int]]:
    """Greedy one-to-one matching of same-class boxes by IoU. Returns (gt index, pred index) pairs."""
    pairs = sorted(((iou(g["box"], p.box), gi, pi) for gi, g in enumerate(gt) for pi, p in enumerate(pred)
                    if g["cls"] == p.cls), reverse=True)
    used_g, used_p, out = set(), set(), []
    for v, gi, pi in pairs:
        if v < thr:
            break
        if gi not in used_g and pi not in used_p:
            used_g.add(gi); used_p.add(pi); out.append((gi, pi))
    return out


def f1(tp, fp, fn):
    return round(2 * tp / (2 * tp + fp + fn), 4) if (tp + fp + fn) else None


def ratio(a, b):
    return round(a / b, 4) if b else None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=HERE / "data")
    ap.add_argument("--split", default="test")
    ap.add_argument("--boxes", choices=["gt", "detector"], default="detector")
    ap.add_argument("--reader", default=str(HERE / "models" / "reader_base" / "best"))
    ap.add_argument("--detector", type=Path, default=HERE / "models" / "detector" / "best.pt")
    ap.add_argument("--urdu", type=Path, default=HERE / "models" / "urdu" / "best.pt")
    ap.add_argument("--drugs", type=Path, default=HERE / "data" / "drug_names.csv")
    ap.add_argument("--device", default=None)
    ap.add_argument("--beams", type=int, default=4)
    ap.add_argument("--no-repeat-ngram", type=int, default=4, help="TrOCR: block repeated n-grams (0 = off)")
    ap.add_argument("--repetition-penalty", type=float, default=0.0, help="TrOCR: e.g. 1.3 (0 = off)")
    ap.add_argument("--iou", type=float, default=0.5, help="IoU for a detected box to count as the annotated one")
    ap.add_argument("--limit", type=int, default=0, help="only the first N pages (quick check)")
    ap.add_argument("--tag", default=None)
    ap.add_argument("--out", type=Path, default=HERE / "results")
    args = ap.parse_args()

    tag = args.tag or f"{Path(args.reader).name}_{args.boxes}"
    pages = [json.loads(line) for line in open(args.data / "pages" / f"{args.split}.jsonl", encoding="utf-8")]
    if args.limit:
        pages = pages[:args.limit]
    rx = RxPipeline.load(args.detector, args.reader, args.urdu, args.drugs, args.device, args.beams,
                         need_detector=args.boxes == "detector",
                         no_repeat_ngram_size=args.no_repeat_ngram, repetition_penalty=args.repetition_penalty)
    drugs: DrugList | None = rx.drugs
    in_list = set(drugs.names) if drugs else set()
    print(f"{len(pages)} {args.split} pages, boxes={args.boxes}, reader={rx.reader.name}, "
          f"drug list {args.drugs.name} ({len(in_list)} names)")

    med = Counter()                     # medicine counters
    med_cer = [0, 0]                    # edit distance, reference chars
    med_split = {True: Counter(), False: Counter()}   # by "true name is in the drug list"
    review = Counter()
    den_cer, den_exact, den_n = [0, 0], 0, 0
    ur_tp, ur_fp, ur_fn = Counter(), Counter(), Counter()
    ur_exact, ur_n = 0, 0
    det = {c: Counter() for c in DETECTOR_CLASSES}
    links = Counter()
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "examples").mkdir(exist_ok=True)
    ex_file = open(args.out / "examples" / f"{tag}.jsonl", "w", encoding="utf-8")
    t0 = time.time()

    for n_page, page in enumerate(pages, 1):
        img = Image.open(args.data / page["image"]).convert("RGB")
        gt = [r for r in page["regions"] if r["cls"] != "masked"]
        if args.boxes == "gt":
            pred = [Box(r["cls"], tuple(map(float, r["box"]))) for r in gt]
        else:
            pred = rx.detector(img)
        rx.read_boxes(img, pred)
        result = assemble(pred, drugs)

        # Which predicted box is which annotated box.
        pairs = align(gt, pred, args.iou if args.boxes == "detector" else 0.99)
        g2p = dict(pairs)
        if args.boxes == "detector":
            for c in DETECTOR_CLASSES:
                n_gt = sum(r["cls"] == c for r in gt)
                n_pred = sum(p.cls == c for p in pred)
                tp = sum(gt[g]["cls"] == c for g, _ in pairs)
                det[c].update(tp=tp, fp=n_pred - tp, fn=n_gt - tp)

        # Medicines: compare each predicted medicine's final name with the true name.
        item_by_box = {tuple(it["medicine"]["box"]): it for it in result["items"]}
        matched_pred = set()
        for gi, g in enumerate(gt):
            if g["cls"] != "medicine" or "text" not in g:
                continue
            true_name = normalize_drug_name(g["text"])[0]
            listed = true_name in in_list
            med["gt"] += 1
            med_split[listed]["gt"] += 1
            pi = g2p.get(gi)
            if pi is None:
                med["missed"] += 1
                continue
            matched_pred.add(pi)
            p = pred[pi]
            it = item_by_box.get(tuple(round(v) for v in p.box))
            read_name = normalize_drug_name(p.text or "")[0]
            final = it["medicine"]["match_name"] if it and it["medicine"]["match_name"] else read_name
            ok = final == true_name
            med["found"] += 1
            med["read_correct"] += read_name == true_name
            med["name_correct"] += ok
            med_split[listed]["name_correct"] += ok
            med_split[listed]["read_correct"] += read_name == true_name
            med_cer[0] += Levenshtein.distance(norm(g["text"]), p.text or "")
            med_cer[1] += max(1, len(norm(g["text"])))
            if it:
                flagged = it["needs_review"]
                review["flagged" if flagged else "accepted"] += 1
                review[("flagged" if flagged else "accepted") + "_correct"] += ok
        n_pred_med = sum(p.cls == "medicine" for p in pred)
        med["predicted"] += n_pred_med
        extra = [it for it in result["items"]
                 if not any(tuple(it["medicine"]["box"]) == tuple(round(v) for v in pred[i].box) for i in matched_pred)]
        med["extra"] += len(extra)
        review["extra_accepted"] += sum(not it["needs_review"] for it in extra)

        # Doses.
        for gi, pi in pairs:
            g, p = gt[gi], pred[pi]
            if g["cls"] == "dosage_en" and "text" in g:
                ref = norm(g["text"])
                den_cer[0] += Levenshtein.distance(ref, p.text or "")
                den_cer[1] += max(1, len(ref))
                den_exact += ref == (p.text or "")
                den_n += 1
            elif g["cls"] == "dosage_ur" and g.get("meanings"):
                t, h = set(g["meanings"]), set(p.meanings)
                ur_exact += t == h
                ur_n += 1
                for lab in URDU_LABELS:
                    ur_tp[lab] += lab in t and lab in h
                    ur_fp[lab] += lab not in t and lab in h
                    ur_fn[lab] += lab in t and lab not in h

        links["doses"] += sum(len(it["doses"]) for it in result["items"]) + len(result["unlinked_doses"])
        links["unlinked"] += len(result["unlinked_doses"])
        links["medicines_without_dose"] += sum(not it["doses"] for it in result["items"])
        links["medicines"] += len(result["items"])
        ex_file.write(json.dumps({"page": page["page"], "doctor": page["doctor"], "result": result},
                                 ensure_ascii=False) + "\n")
        if n_page % 20 == 0:
            print(f"  {n_page}/{len(pages)} pages  ({time.time() - t0:.0f}s)")
    ex_file.close()

    medicine = {
        "true_medicines": med["gt"],
        "name_correct": ratio(med["name_correct"], med["gt"]),          # recall of correct names
        "name_precision": ratio(med["name_correct"], med["predicted"]),
        "read_correct": ratio(med["read_correct"], med["gt"]),
        "cer_of_found": ratio(med_cer[0], med_cer[1]),
        "found": ratio(med["found"], med["gt"]),
        "extra_boxes": med["extra"],
        "in_drug_list": {"share": ratio(med_split[True]["gt"], med["gt"]),
                         "name_correct": ratio(med_split[True]["name_correct"], med_split[True]["gt"])},
        "not_in_drug_list": {"name_correct": ratio(med_split[False]["name_correct"], med_split[False]["gt"]),
                             "read_correct": ratio(med_split[False]["read_correct"], med_split[False]["gt"])},
        "review": {
            "share_flagged": ratio(review["flagged"], review["flagged"] + review["accepted"]),
            "accuracy_when_accepted": ratio(review["accepted_correct"], review["accepted"]),
            "accuracy_when_flagged": ratio(review["flagged_correct"], review["flagged"]),
            "accepted": review["accepted"], "flagged": review["flagged"],
            "extra_boxes_accepted": review["extra_accepted"],
        },
    }
    ur_labels = {lab: {"f1": f1(ur_tp[lab], ur_fp[lab], ur_fn[lab]), "support": ur_tp[lab] + ur_fn[lab]}
                 for lab in URDU_LABELS}
    f1s = [v["f1"] for v in ur_labels.values() if v["support"] and v["f1"] is not None]
    summary = {
        "tag": tag, "split": args.split, "pages": len(pages), "boxes": args.boxes, "reader": rx.reader.name,
        "drug_list": args.drugs.name, "drug_list_size": len(in_list), "seconds": round(time.time() - t0),
        "medicine": medicine,
        "dose_en": {"n": den_n, "cer": ratio(den_cer[0], den_cer[1]), "exact": ratio(den_exact, den_n)},
        "dose_ur": {"n": ur_n, "exact_set_accuracy": ratio(ur_exact, ur_n),
                    "macro_f1": round(sum(f1s) / len(f1s), 4) if f1s else None,
                    "micro_f1": f1(sum(ur_tp.values()), sum(ur_fp.values()), sum(ur_fn.values())),
                    "per_label": ur_labels},
        "linking": {"doses": links["doses"], "unlinked_doses": links["unlinked"],
                    "medicines_without_dose": links["medicines_without_dose"], "medicines": links["medicines"]},
    }
    if args.boxes == "detector":
        summary["detection"] = {c: {"precision": ratio(v["tp"], v["tp"] + v["fp"]),
                                    "recall": ratio(v["tp"], v["tp"] + v["fn"]), "n": v["tp"] + v["fn"]}
                                for c, v in det.items()}
    (args.out / f"eval_{tag}.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")

    m = medicine
    print(f"\n== {tag} ({len(pages)} pages, {summary['seconds']}s)")
    print(f"medicine names correct {m['name_correct']}  (raw reading {m['read_correct']}, CER {m['cer_of_found']},"
          f" found {m['found']}, extra {m['extra_boxes']})")
    print(f"  in drug list ({m['in_drug_list']['share']} of names): {m['in_drug_list']['name_correct']}"
          f"   not in list: {m['not_in_drug_list']['name_correct']}")
    r = m["review"]
    print(f"  flagged for review {r['share_flagged']}; correct when accepted {r['accuracy_when_accepted']}"
          f" ({r['accepted']}), when flagged {r['accuracy_when_flagged']} ({r['flagged']})")
    print(f"English doses: CER {summary['dose_en']['cer']}, exact {summary['dose_en']['exact']} (n={den_n})")
    u = summary["dose_ur"]
    print(f"Urdu doses: exact-set {u['exact_set_accuracy']}, macro-F1 {u['macro_f1']}, micro-F1 {u['micro_f1']} (n={ur_n})")
    if "detection" in summary:
        print("detection (IoU %.1f): " % args.iou + ", ".join(
            f"{c} P{v['precision']} R{v['recall']}" for c, v in summary["detection"].items()))


if __name__ == "__main__":
    main()
