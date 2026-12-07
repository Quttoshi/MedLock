"""③ Train the Urdu dosage classifier.

Each Urdu dose crop gets one or more meanings (morning, night, after_meal, ...), so this is a
multi-label image classifier: EfficientNet-B0 pretrained on ImageNet, with a new 12-output head
trained with binary cross-entropy (one yes/no decision per meaning).

Crops whose text matched no meaning ("other") are left out of training and validation.

Writes to --out (default models/urdu):
  best.pt        weights + label list + image size (the best epoch on validation)
  metrics.json   validation history and the final test result

Usage:
  python train_urdu.py                       # GPU if available
  python train_urdu.py --epochs 1 --batch 8  # quick test
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageOps
from torch import nn
from torch.utils.data import DataLoader, Dataset
from torchvision import models, transforms

from bhcp_common import URDU_LABELS

HERE = Path(__file__).resolve().parent
MEAN, STD = [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]


def letterbox(img: Image.Image, height: int, width: int) -> Image.Image:
    """Resize keeping the aspect ratio, then pad with white to height x width."""
    img = ImageOps.contain(img, (width, height))
    canvas = Image.new("RGB", (width, height), (255, 255, 255))
    canvas.paste(img, ((width - img.width) // 2, (height - img.height) // 2))
    return canvas


class UrduCrops(Dataset):
    def __init__(self, data: Path, split: str, height: int, width: int, train: bool):
        with open(data / "crops_ur" / "labels.csv", encoding="utf-8") as f:
            rows = [r for r in csv.DictReader(f) if r["split"] == split and r["other"] == "0"]
        self.items = [(data / r["path"], [float(r[lab]) for lab in URDU_LABELS]) for r in rows]
        self.height, self.width = height, width
        augment = [
            transforms.RandomAffine(degrees=3, translate=(0.03, 0.05), scale=(0.9, 1.05), fill=255),
            transforms.ColorJitter(brightness=0.3, contrast=0.3),
            transforms.RandomApply([transforms.GaussianBlur(3)], p=0.2),
        ] if train else []
        self.tf = transforms.Compose([*augment, transforms.ToTensor(), transforms.Normalize(MEAN, STD)])

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        path, target = self.items[i]
        img = letterbox(Image.open(path).convert("RGB"), self.height, self.width)
        return self.tf(img), torch.tensor(target)


def build_model(pretrained: bool = True) -> nn.Module:
    weights = models.EfficientNet_B0_Weights.IMAGENET1K_V1 if pretrained else None
    model = models.efficientnet_b0(weights=weights)
    model.classifier[1] = nn.Linear(model.classifier[1].in_features, len(URDU_LABELS))
    return model


@torch.no_grad()
def evaluate(model, loader, device, threshold=0.5) -> dict:
    model.eval()
    preds, targets = [], []
    for x, y in loader:
        with torch.autocast(device.type, enabled=device.type == "cuda"):
            logits = model(x.to(device))
        preds.append((torch.sigmoid(logits.float()) >= threshold).cpu())
        targets.append(y.bool())
    p, t = torch.cat(preds), torch.cat(targets)
    per_label = {}
    for k, lab in enumerate(URDU_LABELS):
        tp = (p[:, k] & t[:, k]).sum().item()
        fp = (p[:, k] & ~t[:, k]).sum().item()
        fn = (~p[:, k] & t[:, k]).sum().item()
        support = int(t[:, k].sum())
        f1 = 2 * tp / (2 * tp + fp + fn) if (tp + fp + fn) else None
        per_label[lab] = {"f1": None if f1 is None else round(f1, 4), "support": support}
    f1s = [v["f1"] for v in per_label.values() if v["support"] and v["f1"] is not None]
    return {
        "exact_set_accuracy": round((p == t).all(1).float().mean().item(), 4),  # every meaning right
        "macro_f1": round(sum(f1s) / len(f1s), 4) if f1s else None,
        "n": len(t),
        "per_label": per_label,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=HERE / "data")
    ap.add_argument("--out", type=Path, default=HERE / "models" / "urdu")
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--height", type=int, default=96)
    ap.add_argument("--width", type=int, default=320)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    random.seed(args.seed); np.random.seed(args.seed); torch.manual_seed(args.seed)
    device = torch.device(f"cuda:{args.device}" if args.device.isdigit() else args.device)
    args.out.mkdir(parents=True, exist_ok=True)

    train_ds = UrduCrops(args.data, "train", args.height, args.width, train=True)
    val_ds = UrduCrops(args.data, "val", args.height, args.width, train=False)
    test_ds = UrduCrops(args.data, "test", args.height, args.width, train=False)
    print(f"crops: train {len(train_ds)}, val {len(val_ds)}, test {len(test_ds)}  device {device}")
    kw = dict(batch_size=args.batch, num_workers=args.workers, pin_memory=device.type == "cuda")
    train_dl = DataLoader(train_ds, shuffle=True, drop_last=True, **kw)
    val_dl, test_dl = DataLoader(val_ds, **kw), DataLoader(test_ds, **kw)

    # Rare meanings (e.g. as_needed) get a larger weight on their positive examples.
    targets = torch.tensor([t for _, t in train_ds.items])
    pos = targets.sum(0).clamp(min=1)
    pos_weight = ((len(targets) - pos) / pos).sqrt().clamp(max=10)

    model = build_model().to(device)
    loss_fn = nn.BCEWithLogitsLoss(pos_weight=pos_weight.to(device))
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=args.lr, total_steps=args.epochs * len(train_dl))
    scaler = torch.amp.GradScaler(enabled=device.type == "cuda")

    history, best = [], (-1.0, -1.0)
    for epoch in range(1, args.epochs + 1):
        model.train()
        t0, total = time.time(), 0.0
        for x, y in train_dl:
            x, y = x.to(device), y.to(device)
            with torch.autocast(device.type, enabled=device.type == "cuda"):
                loss = loss_fn(model(x).float(), y)
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(opt)
            scaler.update()
            sched.step()
            total += loss.item()
        val = evaluate(model, val_dl, device)
        history.append({"epoch": epoch, "loss": round(total / max(1, len(train_dl)), 4),
                        "val_exact": val["exact_set_accuracy"], "val_macro_f1": val["macro_f1"]})
        print(f"epoch {epoch:3d}  loss {history[-1]['loss']:.4f}  val exact {val['exact_set_accuracy']:.3f}"
              f"  macro-F1 {val['macro_f1']}  ({time.time() - t0:.0f}s)")
        score = (val["exact_set_accuracy"], val["macro_f1"] or 0)
        if score > best:
            best = score
            torch.save({"state_dict": model.state_dict(), "labels": URDU_LABELS,
                        "height": args.height, "width": args.width, "threshold": 0.5,
                        "mean": MEAN, "std": STD}, args.out / "best.pt")

    ckpt = torch.load(args.out / "best.pt", map_location=device)
    model.load_state_dict(ckpt["state_dict"])
    test = evaluate(model, test_dl, device)
    print(f"TEST (best checkpoint): exact-set accuracy {test['exact_set_accuracy']}, macro-F1 {test['macro_f1']}")
    (args.out / "metrics.json").write_text(json.dumps(
        {"args": {k: str(v) for k, v in vars(args).items()}, "history": history,
         "best_val": {"exact_set_accuracy": best[0], "macro_f1": best[1]}, "test": test}, indent=1))


if __name__ == "__main__":
    main()
