"""Re-score saved pipeline readings against different drug lists, without running any model.

evaluate.py saves what the reader read on every page (results/examples/<tag>.jsonl). Drug-list
matching happens after reading, so a new list can be compared in seconds on any machine.

Usage:
  python rescore_druglist.py results/examples/reader_base_pipeline.jsonl data/drug_names.csv data/drug_names_train_drap.csv
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from bhcp_common import normalize_drug_name
from evaluate import iou
from rx_pipeline import MATCH_SUGGEST, DrugList

HERE = Path(__file__).resolve().parent


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("readings", type=Path)
    ap.add_argument("lists", type=Path, nargs="+")
    ap.add_argument("--pages", type=Path, default=HERE / "data" / "pages" / "test.jsonl")
    ap.add_argument("--iou", type=float, default=0.5)
    args = ap.parse_args()

    gt = {}
    for line in open(args.pages, encoding="utf-8"):
        p = json.loads(line)
        gt[p["page"]] = [r for r in p["regions"] if r["cls"] == "medicine" and "text" in r]
    reads = [json.loads(line) for line in open(args.readings, encoding="utf-8")]

    # Pair each true medicine with the read medicine box that overlaps it most (same rule as evaluate.py).
    pairs, n_true, n_pred = [], 0, 0
    for r in reads:
        items = [it["medicine"] for it in r["result"]["items"]]
        n_pred += len(items)
        truth = gt[r["page"]]
        n_true += len(truth)
        cand = sorted(((iou(g["box"], m["box"]), gi, mi) for gi, g in enumerate(truth) for mi, m in enumerate(items)),
                      reverse=True)
        used_g, used_m = set(), set()
        for v, gi, mi in cand:
            if v < args.iou:
                break
            if gi not in used_g and mi not in used_m:
                used_g.add(gi); used_m.add(mi)
                pairs.append((normalize_drug_name(truth[gi]["text"])[0], items[mi]["name"]))

    results = {}
    for path in args.lists:
        drugs = DrugList(path)
        listed = set(drugs.names)
        finals = []
        for true_name, read_name in pairs:
            match, score = drugs.match(read_name)
            finals.append(match if match and score >= MATCH_SUGGEST else read_name)
        correct = [f == t for f, (t, _) in zip(finals, pairs)]
        in_list = [t in listed for t, _ in pairs]
        results[path.name] = finals
        print(f"{path.name:32s} {len(drugs.names):6d} names | names correct {sum(correct) / n_true:.3f} of all "
              f"true medicines ({sum(correct)}/{n_true}) | true name in list {sum(in_list) / len(pairs):.3f}"
              f" | correct when in list {sum(c for c, i in zip(correct, in_list)) / max(1, sum(in_list)):.3f}")

    if len(args.lists) >= 2:   # what changed between the first two lists
        a, b = (results[p.name] for p in args.lists[:2])
        fixed = sum(x != t and y == t for x, y, (t, _) in zip(a, b, pairs))
        broken = sum(x == t and y != t for x, y, (t, _) in zip(a, b, pairs))
        print(f"{args.lists[1].name} vs {args.lists[0].name}: {fixed} medicines fixed, {broken} broken")


if __name__ == "__main__":
    main()
