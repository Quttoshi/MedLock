"""Build the drug list used to correct medicine names read by the OCR.

Reads the medicine crops written by prepare_bhcp.py (data/crops_en/labels.csv) and writes
data/drug_names.csv with columns: name, display, count, doctors, source.

- name:     normalised name used for matching ("norvasc v")
- display:  the most common way it was written ("Norvasc-V")
- count:    how many boxes, doctors: how many different doctors wrote it

Only names written by at least --min-doctors different doctors are kept. That drops
one-off misspellings and keeps any patient name labelled as a medicine out of the list,
which later ships inside MedLock.

By default only the train split is used, so the evaluation on test doctors stays fair.
For the list that ships with MedLock, use --splits train,val,test.

Extra lists (for example DRAP generics and brands from scrape_drap_prices.py) can be merged with
--extra a.csv b.csv; each needs a "name" column and becomes its own "source".

Usage:
  python build_druglist.py
  python build_druglist.py --splits train,val,test --out data/drug_names_all.csv
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path

from bhcp_common import normalize_drug_name

HERE = Path(__file__).resolve().parent


def build(labels: Path, splits: set[str], min_doctors: int, extras: list[Path]) -> list[dict]:
    count: Counter = Counter()
    doctors: dict[str, set] = defaultdict(set)
    spellings: dict[str, Counter] = defaultdict(Counter)
    with open(labels, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["kind"] != "medicine" or row["split"] not in splits:
                continue
            name, _ = normalize_drug_name(row["text"])
            if len(name) < 3 or not any(c.isalpha() for c in name):
                continue
            count[name] += 1
            doctors[name].add(row["doctor"])
            spellings[name][row["text"].strip()] += 1

    rows = [{"name": n, "display": spellings[n].most_common(1)[0][0], "count": count[n],
             "doctors": len(doctors[n]), "source": "bhcp"}
            for n in count if len(doctors[n]) >= min_doctors]

    known = {r["name"] for r in rows}
    for extra in extras:   # earlier files win when a name appears in several
        with open(extra, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                name, _ = normalize_drug_name(row["name"])
                if len(name) >= 3 and name not in known:
                    known.add(name)
                    rows.append({"name": name, "display": row["name"].strip().title(), "count": 0,
                                 "doctors": 0, "source": extra.stem})
    rows.sort(key=lambda r: (-r["count"], r["name"]))
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=HERE / "data")
    ap.add_argument("--splits", default="train", help="comma-separated splits to take names from")
    ap.add_argument("--min-doctors", type=int, default=2)
    ap.add_argument("--extra", type=Path, nargs="*", default=[],
                    help="CSVs with a 'name' column to merge, e.g. data/drap_generics.csv data/drap_names.csv")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()

    splits = {s.strip() for s in args.splits.split(",") if s.strip()}
    rows = build(args.data / "crops_en" / "labels.csv", splits, args.min_doctors, args.extra)
    out = args.out or args.data / "drug_names.csv"
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["name", "display", "count", "doctors", "source"])
        w.writeheader()
        w.writerows(rows)
    by_source = Counter(r["source"] for r in rows)
    print(f"{len(rows)} names from splits {sorted(splits)} -> {out}  ({dict(by_source)})")


if __name__ == "__main__":
    main()
