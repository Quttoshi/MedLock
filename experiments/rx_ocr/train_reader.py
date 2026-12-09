"""② Fine-tune TrOCR to read English medicine names and doses from crops.

TrOCR is an encoder-decoder transformer: a vision encoder looks at the crop and a text
decoder writes the characters one token at a time. We start from Microsoft's checkpoint
already trained on handwriting (IAM) and continue training on BHCP crops.

Targets are lowercased by default: the dataset writes the same drug as "Panadol" and
"panadol", and matching against the drug list ignores case anyway.

Metrics (on lowercased, whitespace-normalised text):
  CER    character error rate = edit distance / reference length (lower is better)
  exact  share of crops read exactly right

Usage:
  python train_reader.py --eval-only --split test                  # pretrained baseline, no training
  python train_reader.py --model small --max-steps 20 --batch 4    # quick test
  python train_reader.py --device 0 --batch 8                      # full run, 8 GB+ GPU
  python train_reader.py --device 0 --batch 4 --accum 4 --adafactor --grad-ckpt   # 6 GB GPU
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from rapidfuzz.distance import Levenshtein
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms
from transformers import TrOCRProcessor, VisionEncoderDecoderModel, get_linear_schedule_with_warmup
from transformers.optimization import Adafactor

HERE = Path(__file__).resolve().parent
MODEL_IDS = {"base": "microsoft/trocr-base-handwritten", "small": "microsoft/trocr-small-handwritten"}


def norm(text: str) -> str:
    return " ".join(text.lower().split())


class EnglishCrops(Dataset):
    def __init__(self, data: Path, split: str, kinds: set[str], processor, train: bool, lowercase: bool):
        with open(data / "crops_en" / "labels.csv", encoding="utf-8") as f:
            rows = [r for r in csv.DictReader(f) if r["split"] == split and r["kind"] in kinds]
        self.items = [(data / r["path"], norm(r["text"]) if lowercase else r["text"].strip(), r["kind"])
                      for r in rows]
        self.processor = processor
        self.augment = transforms.Compose([
            transforms.RandomAffine(degrees=2, shear=4, scale=(0.92, 1.05), fill=255),
            transforms.ColorJitter(brightness=0.3, contrast=0.3),
            transforms.RandomApply([transforms.GaussianBlur(3)], p=0.2),
        ]) if train else None

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        path, text, kind = self.items[i]
        img = Image.open(path).convert("RGB")
        if self.augment:
            img = self.augment(img)
        return self.processor(images=img, return_tensors="pt").pixel_values[0], text, kind


class Collate:
    """Batches crops and tokenises their text. A class (not a closure) so Windows workers can pickle it."""

    def __init__(self, tokenizer, max_len: int):
        self.tokenizer, self.max_len = tokenizer, max_len

    def __call__(self, batch):
        pixels, texts, kinds = zip(*batch)
        labels = self.tokenizer(list(texts), padding=True, max_length=self.max_len, truncation=True,
                                return_tensors="pt").input_ids
        labels[labels == self.tokenizer.pad_token_id] = -100  # padding is ignored by the loss
        return {"pixel_values": torch.stack(pixels), "labels": labels, "texts": list(texts), "kinds": list(kinds)}


def _first(*values):
    return next((v for v in values if v is not None), None)


def configure_tokens(model, tokenizer, max_len: int, beams: int) -> None:
    """Make the training config and the generation config agree on the special tokens.

    The pretrained TrOCR checkpoints start decoding with token 2 (</s>, as in fairseq), and
    store it in the generation or decoder config while model.config leaves it empty. So the
    checkpoint's own values come first; the tokenizer is only a last resort.
    """
    cfg, gen = model.config, model.generation_config
    cfg.decoder_start_token_id = _first(cfg.decoder_start_token_id, gen.decoder_start_token_id,
                                        cfg.decoder.decoder_start_token_id, tokenizer.eos_token_id)
    cfg.pad_token_id = _first(cfg.pad_token_id, gen.pad_token_id, cfg.decoder.pad_token_id, tokenizer.pad_token_id)
    cfg.eos_token_id = _first(cfg.eos_token_id, gen.eos_token_id, cfg.decoder.eos_token_id, tokenizer.eos_token_id)
    gen.decoder_start_token_id, gen.pad_token_id, gen.eos_token_id = (
        cfg.decoder_start_token_id, cfg.pad_token_id, cfg.eos_token_id)
    gen.max_new_tokens, gen.num_beams = max_len, beams


def amp_dtype(device: torch.device):
    if device.type != "cuda":
        return None
    try:   # T4 and older report bf16 as "supported" through slow emulation; use fp16 there
        native_bf16 = torch.cuda.is_bf16_supported(including_emulation=False)
    except TypeError:
        native_bf16 = torch.cuda.is_bf16_supported()
    return torch.bfloat16 if native_bf16 else torch.float16


@torch.no_grad()
def evaluate(model, processor, loader, device, beams: int) -> dict:
    model.eval()
    dtype = amp_dtype(device)
    refs, hyps, kinds = [], [], []
    for batch in loader:
        with torch.autocast(device.type, dtype=dtype or torch.float32, enabled=dtype is not None):
            # use_cache: gradient checkpointing turns the decoder cache off, which makes generation very slow
            # no_repeat_ngram_size as in rx_pipeline: without it short crops ("1+1+1") loop and swamp the CER
            ids = model.generate(batch["pixel_values"].to(device), num_beams=beams, use_cache=True,
                                 no_repeat_ngram_size=4)
        hyps += [norm(t) for t in processor.batch_decode(ids, skip_special_tokens=True)]
        refs += [norm(t) for t in batch["texts"]]
        kinds += batch["kinds"]

    def score(idx):
        if not idx:
            return None
        dist = sum(Levenshtein.distance(refs[i], hyps[i]) for i in idx)
        chars = sum(max(1, len(refs[i])) for i in idx)
        return {"cer": round(dist / chars, 4), "exact": round(sum(refs[i] == hyps[i] for i in idx) / len(idx), 4),
                "n": len(idx)}

    every = list(range(len(refs)))
    return {"all": score(every),
            **{k: score([i for i in every if kinds[i] == k]) for k in sorted(set(kinds))},
            "examples": [{"ref": refs[i], "hyp": hyps[i]} for i in every[:25]]}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=HERE / "data")
    ap.add_argument("--out", type=Path, default=HERE / "models" / "reader")
    ap.add_argument("--model", default="base", help="base, small, a Hugging Face id or a local folder")
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--kinds", default="medicine,dosage_en", help="crop kinds to train and evaluate on")
    ap.add_argument("--extra-train-kinds", default="",
                    help="kinds added to training only, e.g. medical_text (val/test stay the same)")
    ap.add_argument("--epochs", type=int, default=12)
    ap.add_argument("--max-steps", type=int, default=0, help="stop after this many optimiser steps (memory test)")
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--accum", type=int, default=1, help="gradient accumulation steps")
    ap.add_argument("--lr", type=float, default=3e-5)
    ap.add_argument("--adafactor", action="store_true", help="Adafactor instead of AdamW (much less GPU memory)")
    ap.add_argument("--grad-ckpt", action="store_true", help="gradient checkpointing (less memory, ~30%% slower)")
    ap.add_argument("--max-len", type=int, default=48, help="max tokens per text")
    ap.add_argument("--beams", type=int, default=4, help="beam search width for the final test")
    ap.add_argument("--keep-case", action="store_true")
    ap.add_argument("--eval-only", action="store_true", help="evaluate --model without training")
    ap.add_argument("--split", default="test", help="split for --eval-only")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    random.seed(args.seed); np.random.seed(args.seed); torch.manual_seed(args.seed)
    device = torch.device(f"cuda:{args.device}" if args.device.isdigit() else args.device)
    model_id = MODEL_IDS.get(args.model, args.model)
    kinds = {k.strip() for k in args.kinds.split(",")}
    args.out.mkdir(parents=True, exist_ok=True)

    processor = TrOCRProcessor.from_pretrained(model_id)
    model = VisionEncoderDecoderModel.from_pretrained(model_id).to(device)
    configure_tokens(model, processor.tokenizer, args.max_len, args.beams)
    collate = Collate(processor.tokenizer, args.max_len)
    kw = dict(collate_fn=collate, num_workers=args.workers, pin_memory=device.type == "cuda")
    lower = not args.keep_case

    if args.eval_only:
        ds = EnglishCrops(args.data, args.split, kinds, processor, train=False, lowercase=lower)
        res = evaluate(model, processor, DataLoader(ds, batch_size=args.batch, **kw), device, args.beams)
        name = Path(model_id).name
        (args.out / f"eval_{name}_{args.split}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
        print(f"{model_id} on {args.split}: {json.dumps({k: v for k, v in res.items() if k != 'examples'})}")
        return

    extra = {k.strip() for k in args.extra_train_kinds.split(",") if k.strip()}
    train_ds = EnglishCrops(args.data, "train", kinds | extra, processor, train=True, lowercase=lower)
    val_ds = EnglishCrops(args.data, "val", kinds, processor, train=False, lowercase=lower)
    test_ds = EnglishCrops(args.data, "test", kinds, processor, train=False, lowercase=lower)
    print(f"{model_id}: crops train {len(train_ds)}, val {len(val_ds)}, test {len(test_ds)}  device {device}")
    train_dl = DataLoader(train_ds, batch_size=args.batch, shuffle=True, drop_last=True, **kw)
    val_dl = DataLoader(val_ds, batch_size=args.batch * 2, **kw)
    test_dl = DataLoader(test_ds, batch_size=args.batch * 2, **kw)

    if args.grad_ckpt:
        model.gradient_checkpointing_enable()
        model.config.decoder.use_cache = False
    if args.adafactor:
        opt = Adafactor(model.parameters(), lr=args.lr, scale_parameter=False, relative_step=False, warmup_init=False)
    else:
        opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    steps_per_epoch = math.ceil(len(train_dl) / args.accum)
    total_steps = args.max_steps or args.epochs * steps_per_epoch
    sched = get_linear_schedule_with_warmup(opt, max(1, int(0.05 * total_steps)), total_steps)
    dtype = amp_dtype(device)
    scaler = torch.amp.GradScaler(enabled=dtype == torch.float16)

    history, best_cer, step = [], float("inf"), 0
    epochs = args.epochs if not args.max_steps else math.ceil(args.max_steps / steps_per_epoch)
    for epoch in range(1, epochs + 1):
        model.train()
        t0, total, n = time.time(), 0.0, 0
        for i, batch in enumerate(train_dl):
            with torch.autocast(device.type, dtype=dtype or torch.float32, enabled=dtype is not None):
                loss = model(pixel_values=batch["pixel_values"].to(device), labels=batch["labels"].to(device)).loss
            scaler.scale(loss / args.accum).backward()
            total, n = total + loss.item(), n + 1
            if (i + 1) % args.accum == 0:
                scaler.unscale_(opt)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                scaler.step(opt)
                scaler.update()
                opt.zero_grad(set_to_none=True)
                sched.step()
                step += 1
                if args.max_steps and step >= args.max_steps:
                    break
        val = evaluate(model, processor, val_dl, device, beams=1)
        history.append({"epoch": epoch, "step": step, "loss": round(total / max(1, n), 4),
                        "val_cer": val["all"]["cer"], "val_exact": val["all"]["exact"]})
        mem = f"  peak GPU {torch.cuda.max_memory_allocated(device) / 2**30:.1f} GB" if device.type == "cuda" else ""
        print(f"epoch {epoch:2d}  step {step}  loss {history[-1]['loss']:.4f}  val CER {val['all']['cer']:.4f}"
              f"  exact {val['all']['exact']:.3f}  ({time.time() - t0:.0f}s){mem}  | "
              + "  ".join(f"{k} {val[k]['cer']:.3f}" for k in sorted(kinds) if val.get(k)), flush=True)
        if val["all"]["cer"] < best_cer:
            best_cer = val["all"]["cer"]
            model.save_pretrained(args.out / "best")
            processor.save_pretrained(args.out / "best")
        if args.max_steps and step >= args.max_steps:
            break

    model = VisionEncoderDecoderModel.from_pretrained(args.out / "best").to(device)
    configure_tokens(model, processor.tokenizer, args.max_len, args.beams)
    test = evaluate(model, processor, test_dl, device, beams=args.beams)
    print(f"TEST (best checkpoint, beams={args.beams}): {json.dumps({k: v for k, v in test.items() if k != 'examples'})}")
    (args.out / "metrics.json").write_text(json.dumps(
        {"model": model_id, "args": {k: str(v) for k, v in vars(args).items()}, "history": history,
         "best_val_cer": best_cer, "test": test}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
