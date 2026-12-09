"""Collect the evaluation results into the accuracy summary MedLock shows in the app.

Reads results/eval_*.json (from evaluate.py) and the drug-list comparison, and writes
backend/app/services/rx_ocr/accuracy.json. Every number comes from those files.

Usage:
  python export_accuracy.py
  python export_accuracy.py --drug-lists "BHCP training names=204:0.348" "+ DRAP brands and generics=10390:0.354"
  python export_accuracy.py --pipeline C_new_detector --drug-lists-note "Measured with the first detector."
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent.parent / "backend" / "app" / "services" / "rx_ocr" / "accuracy.json"

READERS = [  # (eval tag, name shown in the app, description)
    ("tesseract_gt", "Tesseract 5", "Standard OCR engine, no training on handwriting"),
    ("trocr_pretrained_gt", "TrOCR-base (not fine-tuned)", "Microsoft's handwriting model as downloaded"),
    ("reader_base_medtext_gt_norep", "TrOCR-base + diagnosis words", "Fine-tuned with 231 extra diagnosis/symptom crops"),
    ("reader_base_gt_norep", "TrOCR-base fine-tuned (used in MedLock)", "Fine-tuned on 2,848 BHCP crops"),
]


def load(tag: str) -> dict:
    return json.loads((HERE / "results" / f"eval_{tag}.json").read_text(encoding="utf-8"))


def pct(v):
    return None if v is None else round(100 * v, 1)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pipeline", default="reader_base_pipeline")
    ap.add_argument("--drug-lists", nargs="*", default=[
        "BHCP training names=204:0.348",
        "+ DRAP generic names=770:0.349",
        "+ DRAP generics and brands=10390:0.354",
    ], help="label=names:share of medicines correct (from rescore_druglist.py)")
    ap.add_argument("--drug-lists-note", default=None,
                    help="e.g. which detector the drug-list comparison was measured with")
    args = ap.parse_args()

    readers = []
    for tag, name, desc in READERS:
        e = load(tag)
        m = e["medicine"]
        readers.append({
            "name": name, "description": desc,
            "medicine_names_correct": pct(m["name_correct"]),
            "medicine_names_correct_in_list": pct(m["in_drug_list"]["name_correct"]),
            "medicine_cer": m["cer_of_found"],
            "english_doses_exact": pct(e["dose_en"]["exact"]),
            "english_dose_cer": e["dose_en"]["cer"],
        })

    p = load(args.pipeline)
    m = p["medicine"]
    det = p["detection"]
    urdu = p["dose_ur"]
    summary = {
        "test_set": {
            "dataset": "BHCP-DOC (Bukhari et al., ICPR 2026)",
            "pages": p["pages"],
            "doctors": 32,
            "note": "Prescriptions from 32 doctors whose handwriting the models never saw during training.",
        },
        "readers": readers,
        "pipeline": {
            "medicines_found": pct(m["found"]),
            "medicine_names_correct": pct(m["name_correct"]),
            "medicine_names_correct_in_list": pct(m["in_drug_list"]["name_correct"]),
            "names_in_drug_list": pct(m["in_drug_list"]["share"]),
            "flagged_for_review": pct(m["review"]["share_flagged"]),
            "correct_when_not_flagged": pct(m["review"]["accuracy_when_accepted"]),
            "english_doses_found": pct(det["dosage_en"]["recall"]),
            "urdu_doses_found": pct(det["dosage_ur"]["recall"]),
            "urdu_meanings_micro_f1": urdu["micro_f1"],
            "urdu_meanings_all_right": pct(urdu["exact_set_accuracy"]),
        },
        "urdu_meanings": {k: v["f1"] for k, v in urdu["per_label"].items() if v["support"] >= 10},
        "detection": {k: {"precision": pct(v["precision"]), "recall": pct(v["recall"])} for k, v in det.items()},
        "drug_lists": [
            {"list": label, "names": int(rest.split(":")[0]), "medicine_names_correct": pct(float(rest.split(":")[1]))}
            for label, rest in (s.split("=", 1) for s in args.drug_lists)
        ],
        "drug_lists_note": args.drug_lists_note,
        "limits": [
            f"A medicine name not in the drug list is read fully correctly only about "
            f"{pct(m['not_in_drug_list']['read_correct']):.0f}% of the time.",
            f"The detector finds only about {pct(det['dosage_en']['recall']):.0f}% of English dose boxes.",
            *([f"A strength written in its own box (such as “500mg” after the name) is found about "
               f"{pct(det['strength']['recall']):.0f}% of the time but is not yet read reliably; "
               f"a strength written as part of the name is read with it."]
              if det.get("strength", {}).get("recall") is not None else []),
            "Which dose belongs to which medicine cannot be measured: the dataset does not record it.",
            "Results are suggestions: every prescription is checked by a doctor before it counts as verified.",
        ],
        "measures": {
            "medicine_names_correct": "Share of all medicines on the page whose final name exactly matches what the doctor wrote.",
            "cer": "Character error rate: share of letters that had to be corrected (lower is better).",
            "micro_f1": "Balance of precision and recall over all Urdu dose meanings (1.0 is perfect).",
        },
    }
    OUT.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(f"wrote {OUT}")
    for r in readers:
        print(f"  {r['name']:42s} names {r['medicine_names_correct']}%  CER {r['medicine_cer']}")
    print(f"  pipeline: names {summary['pipeline']['medicine_names_correct']}%, "
          f"Urdu micro-F1 {summary['pipeline']['urdu_meanings_micro_f1']}")


if __name__ == "__main__":
    main()
