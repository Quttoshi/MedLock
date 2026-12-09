"""① Train the YOLO detector that finds boxes on a prescription page.

Classes: medicine, dosage_en, dosage_ur, numeric, text, strength (see bhcp_common.DETECTOR_CLASSES).
Starts from YOLO11s pretrained on COCO and fine-tunes on the masked BHCP pages.
Horizontal flips are turned off because flipped handwriting is not realistic.

After training, the best checkpoint is evaluated on the test doctors, and
mAP@0.5 per class is written to --out/metrics.json. The weights are copied to --out/best.pt.

Usage:
  python train_detector.py --device 0 --batch 4                         # 6-8 GB GPU
  python train_detector.py --device 0 --batch 2 --imgsz 640 --epochs 1  # quick test on a 4 GB GPU
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from ultralytics import YOLO

from bhcp_common import DETECTOR_CLASSES

HERE = Path(__file__).resolve().parent


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=HERE / "data")
    ap.add_argument("--out", type=Path, default=HERE / "models" / "detector")
    # Kept in this folder (git-ignored *.pt). Run the script from this folder too: ultralytics'
    # AMP check downloads yolo11n.pt into the current directory.
    ap.add_argument("--model", default=str(HERE / "yolo11s.pt"), help="starting weights")
    ap.add_argument("--device", default="0", help="GPU index, or cpu")
    ap.add_argument("--epochs", type=int, default=150)
    ap.add_argument("--patience", type=int, default=30, help="stop after this many epochs without improvement")
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--imgsz", type=int, default=1024)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--cache", default="ram", choices=["ram", "disk", "none"],
                    help="keep decoded images in RAM (about 1.5 GB) so a slow disk doesn't slow training")
    ap.add_argument("--name", default="detector")
    ap.add_argument("--project", type=Path, default=HERE / "runs",
                    help="where runs are saved (e.g. a Drive folder on Colab, so a disconnect loses nothing)")
    args = ap.parse_args()

    # A copy of data.yaml with an absolute path, so the run works from any folder.
    data_yaml = HERE / "runs" / f"{args.name}_data.yaml"
    data_yaml.parent.mkdir(parents=True, exist_ok=True)
    root = (args.data / "yolo").resolve()
    data_yaml.write_text(
        f"path: {root.as_posix()}\ntrain: images/train\nval: images/val\ntest: images/test\n"
        f"names: {json.dumps(dict(enumerate(DETECTOR_CLASSES)))}\n", encoding="utf-8")

    model = YOLO(args.model)
    model.train(
        data=str(data_yaml), epochs=args.epochs, patience=args.patience, imgsz=args.imgsz,
        batch=args.batch, device=args.device, workers=args.workers, amp=True, seed=42,
        cache=False if args.cache == "none" else args.cache,
        project=str(args.project), name=args.name, exist_ok=True,
        fliplr=0.0, flipud=0.0, degrees=2.0, cos_lr=True, close_mosaic=10, plots=True,
    )

    best = args.project / args.name / "weights" / "best.pt"
    args.out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best, args.out / "best.pt")

    metrics = YOLO(str(best)).val(data=str(data_yaml), split="test", imgsz=args.imgsz, batch=args.batch,
                                  device=args.device, project=str(args.project), name=f"{args.name}_test",
                                  exist_ok=True)
    per_class = {DETECTOR_CLASSES[c]: round(float(metrics.box.ap50[i]), 4)
                 for i, c in enumerate(metrics.box.ap_class_index)}
    result = {
        "test_mAP50": round(float(metrics.box.map50), 4),
        "test_mAP50_95": round(float(metrics.box.map), 4),
        "test_precision": round(float(metrics.box.mp), 4),
        "test_recall": round(float(metrics.box.mr), 4),
        "test_mAP50_per_class": per_class,
        "args": {k: str(v) for k, v in vars(args).items()},
    }
    (args.out / "metrics.json").write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
