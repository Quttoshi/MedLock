"""Download DRAP's public drug price list (https://e.dra.gov.pk/public/price) as a CSV.

The list is public, and the site's robots.txt allows crawling. The script fetches one page at a time
with a pause between requests, and resumes where it stopped if run again.

Writes data/drap_prices.csv with: product, reg_no, manufacturer, category, pack, price, effective, page.
Then build_druglist.py --extra data/drap_names.csv adds the brand names to the drug list
(see drap_to_names below).

Usage:
  python scrape_drap_prices.py                 # all pages, ~20 min
  python scrape_drap_prices.py --last 5        # quick test
  python scrape_drap_prices.py --names-only    # just rebuild data/drap_names.csv from the CSV
"""
from __future__ import annotations

import argparse
import csv
import html
import re
import time
import urllib.request
from pathlib import Path

from bhcp_common import normalize_drug_name

HERE = Path(__file__).resolve().parent
URL = "https://e.dra.gov.pk/public/price?page={}"
FIELDS = ["product", "reg_no", "manufacturer", "category", "pack", "price", "effective", "page"]
UA = "Mozilla/5.0 (academic project; drug-name list for OCR spell-checking)"

# Dosage-form words: the brand name is what comes before the first of these or the first number.
_FORM = re.compile(r"\b(?:tablets?|tabs?|capsules?|caps?|syrup|syp|suspension|susp|injections?|inj|infusion|"
                   r"drops?|cream|ointment|gel|lotion|sachets?|powder|solution|soln|inhaler|spray|"
                   r"suppositor(?:y|ies)|vials?|ampoules?|elixir|emulsion|granules|lozenges?|patch|"
                   r"for\s+(?:oral|injection)|oral|i\.?v\.?|i\.?m\.?)\b", re.I)


def cell_text(c: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()


def parse(page_html: str, page: int) -> list[dict]:
    rows = []
    for tr in re.findall(r"<tr.*?</tr>", page_html, re.S):
        cells = [cell_text(c) for c in re.findall(r"<td.*?</td>", tr, re.S)]
        if len(cells) >= 7:
            rows.append(dict(zip(FIELDS, cells[:7] + [str(page)])))
    return rows


def last_page(page_html: str) -> int:
    pages = [int(p) for p in re.findall(r"public/price\?page=(\d+)", page_html)]
    return max(pages) if pages else 1


def fetch(page: int, retries: int = 4) -> str:
    for attempt in range(retries):
        try:
            req = urllib.request.Request(URL.format(page), headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:  # network hiccup: back off and retry
            if attempt == retries - 1:
                raise
            print(f"  page {page}: {e}; retrying")
            time.sleep(5 * (attempt + 1))
    return ""


def brand_of(product: str) -> str:
    """'Panadol 500mg Tablet Paracetamol' -> 'panadol'; 'Augmentin 625 mg Tablets' -> 'augmentin'."""
    head = re.split(r"\d|\(|\[|\beach\b|\bcontains?\b|\bvaccine\b|…|\.\.\.", product, maxsplit=1, flags=re.I)[0]
    head = _FORM.split(head, maxsplit=1)[0]
    words = normalize_drug_name(head)[0].split()
    return " ".join(words[:3])   # prescriptions name the brand in 1-3 words


def drap_to_names(csv_path: Path, out: Path) -> int:
    """One row per distinct brand name, for build_druglist.py --extra."""
    counts: dict[str, int] = {}
    display: dict[str, str] = {}
    with open(csv_path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            name = brand_of(row["product"])
            if len(name) >= 3 and not name.isdigit():
                counts[name] = counts.get(name, 0) + 1
                display.setdefault(name, row["product"].split("  ")[0][:60])
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["name", "products", "example"])
        for name in sorted(counts):
            w.writerow([name, counts[name], display[name]])
    return len(counts)


# Words that appear in many companies' product descriptions but are not drug names.
_NOT_GENERIC = set("""
tablet tablets capsule capsules syrup suspension injection infusion solution drops cream ointment lotion
powder sachet sachets inhaler spray vial vials ampoule ampoules each contains contain containing coated film
release extended sustained modified delayed prolonged chewable dispersible effervescent enteric oral topical
hydrochloride hydrochlor sodium potassium maleate besylate besilate mesylate fumarate succinate tartrate
citrate sulphate sulfate phosphate acetate bromide chloride trihydrate dihydrate monohydrate anhydrous
magnesium hemihydrate hyclate dipropionate propionate valerate equivalent equivalents strength micronized
specification specifications pharmacopoeia pharmacopeia usp innovator manufacturer s.r water sterile
dextrose glucose normal saline pvt ltd limited pharma pharmaceuticals pharmaceutical laboratories labs
industries dml dsl plain forte fort plus daily adult adults child children infant paediatric pediatric
units unit dose doses single prefilled syringe syringes bottle pack blister strip base free human
pellets elemental complex hydroxide lactate granules pentahydrate metered dispersion isophane micronised
disintegrating emulsion vaginal viginal orally gastro resistant combination concentrate liquid
""".split())
# DRAP text often runs words together ("mgLumefantrine", "containsIron"); cut those prefixes off.
_GLUED = re.compile(r"^(?:mg|ml|mcg|contains?|conatins?|tablets?|each|capsules?)(?=[a-z]{5,})")


def drap_generics(csv_path: Path, out: Path, min_makers: int = 3) -> int:
    """Generic (active ingredient) names: words used by at least `min_makers` different manufacturers.

    A brand belongs to one company; a generic such as paracetamol appears in many companies' products.
    """
    makers: dict[str, set] = {}
    products: dict[str, int] = {}
    with open(csv_path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            maker = re.split(r"\bD[MS]L\b", row["manufacturer"])[0].strip().lower()
            words = {_GLUED.sub("", w) for w in re.findall(r"[a-z]{5,}", row["product"].lower())}
            for w in words - _NOT_GENERIC:
                makers.setdefault(w, set()).add(maker)
                products[w] = products.get(w, 0) + 1
    names = sorted(w for w, m in makers.items() if len(m) >= min_makers)
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["name", "manufacturers", "products"])
        for n in names:
            w.writerow([n, len(makers[n]), products[n]])
    return len(names)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=HERE / "data" / "drap_prices.csv")
    ap.add_argument("--names", type=Path, default=HERE / "data" / "drap_names.csv")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between requests")
    ap.add_argument("--last", type=int, default=0, help="stop after this page (0 = all)")
    ap.add_argument("--names-only", action="store_true")
    args = ap.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)

    if not args.names_only:
        done = set()
        if args.out.exists():
            with open(args.out, encoding="utf-8") as f:
                done = {int(r["page"]) for r in csv.DictReader(f)}
        first = fetch(1)
        total = args.last or last_page(first)
        new_file = not args.out.exists()
        with open(args.out, "a", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, FIELDS)
            if new_file:
                w.writeheader()
            for page in range(1, total + 1):
                if page in done:
                    continue
                rows = parse(first if page == 1 else fetch(page), page)
                w.writerows(rows)
                f.flush()
                if page % 50 == 0 or page == total:
                    print(f"  page {page}/{total}", flush=True)
                time.sleep(args.delay)
        print(f"saved {args.out}")

    n = drap_to_names(args.out, args.names)
    print(f"{n} distinct brand names -> {args.names}")
    generics = args.names.with_name("drap_generics.csv")
    n = drap_generics(args.out, generics)
    print(f"{n} generic names -> {generics}")


if __name__ == "__main__":
    main()
