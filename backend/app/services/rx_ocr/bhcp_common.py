"""Shared helpers for reading BHCP-DOC and labelling its boxes.

BHCP-DOC: academic, non-commercial use only; cite Bukhari et al., ICPR 2026; no redistribution.
Nothing here prints or returns the text of Personal Information boxes.
"""
from __future__ import annotations

import json
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import PurePosixPath

# ---------------------------------------------------------------- classes

# Detector classes, in YOLO index order. "strength" (500mg, 5/60) was added in v2 of the labels; the
# first five keep their indices, so a v1 detector (5 classes) still works with the pipeline.
DETECTOR_CLASSES = ["medicine", "dosage_en", "dosage_ur", "numeric", "text", "strength"]

# Meanings the Urdu dosage classifier predicts (multi-label).
URDU_LABELS = [
    "morning", "noon", "evening", "night", "daily", "after_meal", "before_meal",
    "continue", "days", "weeks_months", "count", "as_needed",
]

PERSONAL = "Personal Information"
# Attribute names as spelled in the dataset -> one canonical name.
FIELD_ALIASES = {
    "Personal Info": PERSONAL,
    "Diagnostic": "Dignostic",
    "dignostic": "Dignostic",
    "Symptons": "Symptoms",
    "Symptom": "Symptoms",
}
# Attributes that are not box content.
IGNORED_ATTRIBUTES = {"Language", "name", "type", "image_quality"}

# Field -> detector class. When several fields are filled, the first in this order wins.
FIELD_PRIORITY = [
    ("Medicine Name", "medicine"),
    ("Dosage", "dosage"),
    ("Numeric Data", "numeric"),
    ("Text", "text"),
    ("Dignostic", "text"),
    ("Symptoms", "text"),
]


# ---------------------------------------------------------------- annotations

@dataclass
class Region:
    x: float
    y: float
    w: float
    h: float
    fields: dict[str, str]          # canonical field -> non-empty text
    language: str | None            # the dataset's Language attribute, often missing

    @property
    def is_personal(self) -> bool:
        return PERSONAL in self.fields

    @property
    def is_ambiguous(self) -> bool:
        return len(self.fields) > 1


@dataclass
class Page:
    doctor: str          # folder name, e.g. "dr12"
    filename: str        # e.g. "dr12_3.jpg"
    member: str          # path of the image inside the zip
    regions: list[Region] = field(default_factory=list)
    rotated: bool = False  # set by prepare_bhcp.py when the page was turned using EXIF


def _region_from_via(raw: dict) -> Region | None:
    shape = raw.get("shape_attributes") or {}
    if shape.get("name") != "rect":
        return None
    try:
        x, y, w, h = (float(shape[k]) for k in ("x", "y", "width", "height"))
    except (KeyError, TypeError, ValueError):
        return None
    fields: dict[str, str] = {}
    language = None
    for name, value in (raw.get("region_attributes") or {}).items():
        if name == "Language":
            language = value if isinstance(value, str) and value.strip() else None
            continue
        if name in IGNORED_ATTRIBUTES or not isinstance(value, str):
            continue
        text = " ".join(value.split())
        if text:
            fields[FIELD_ALIASES.get(name, name)] = text
    return Region(x, y, w, h, fields, language)


def load_pages(zip_path: str) -> tuple[list[Page], dict]:
    """Read every VIA JSON in the zip. Returns annotated pages and loading stats.

    Handles both JSON layouts (with and without `_via_img_metadata`) and keeps one entry
    per image filename (the one with the most regions) when JSON files overlap.
    """
    zf = zipfile.ZipFile(zip_path)
    names = zf.namelist()
    images = {PurePosixPath(n).name: n for n in names
              if n.lower().endswith((".jpg", ".jpeg", ".png"))}
    best: dict[str, Page] = {}
    stats = {"json_files": 0, "json_without_metadata_key": 0, "entries": 0,
             "duplicate_entries": 0, "entries_without_image": 0, "non_rect_or_bad": 0}

    for name in sorted(n for n in names if n.lower().endswith(".json")):
        stats["json_files"] += 1
        data = json.loads(zf.read(name).decode("utf-8-sig"))
        if "_via_img_metadata" not in data:
            stats["json_without_metadata_key"] += 1
        meta = data.get("_via_img_metadata", data)
        for entry in meta.values():
            if not isinstance(entry, dict) or "regions" not in entry:
                continue
            stats["entries"] += 1
            filename = entry.get("filename", "")
            member = images.get(filename)
            if member is None:
                stats["entries_without_image"] += 1
                continue
            raw_regions = entry["regions"]
            if isinstance(raw_regions, dict):
                raw_regions = list(raw_regions.values())
            regions = []
            for raw in raw_regions:
                region = _region_from_via(raw)
                if region is None:
                    stats["non_rect_or_bad"] += 1
                else:
                    regions.append(region)
            page = Page(PurePosixPath(member).parent.name, filename, member, regions)
            if filename in best:
                stats["duplicate_entries"] += 1
                if len(regions) <= len(best[filename].regions):
                    continue
            best[filename] = page

    stats["images_in_zip"] = len(images)
    stats["images_with_entry"] = len(best)
    stats["images_without_entry"] = len(images) - len(best)
    return [best[k] for k in sorted(best)], stats


# ---------------------------------------------------------------- script / language

_ARABIC = r"؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿"
_ARABIC_LETTER = re.compile(f"[{_ARABIC}]")
_LATIN_LETTER = re.compile(r"[A-Za-z]")


def script_of(text: str, fallback: str | None = None) -> str:
    """'ur' if the text is mostly Arabic-script letters, 'en' if mostly Latin.

    Text with no letters (e.g. "1+1") uses the dataset's Language attribute, else 'en'.
    """
    ar = len(_ARABIC_LETTER.findall(text))
    la = len(_LATIN_LETTER.findall(text))
    if ar or la:
        return "ur" if ar > la else "en"
    if fallback and fallback.lower().startswith("urdu"):
        return "ur"
    return "en"


def region_class(region: Region) -> str | None:
    """Detector class for a non-personal region, or None if it has no content.

    English boxes are classed by what they say, not by which field the annotator filled in: in
    BHCP-DOC most "1+0+1" doses and "500mg" strengths were typed as Numeric Data, and many English
    "Dosage" boxes hold only a form word such as "tab". (v2 labels; see english_kind.)
    """
    for field_name, cls in FIELD_PRIORITY:
        if field_name in region.fields:
            text = region.fields[field_name]
            if cls == "dosage":
                if script_of(text, region.language) == "ur":
                    return "dosage_ur"
                return {"strength": "strength", "form": "text"}.get(english_kind(text), "dosage_en")
            if cls == "numeric":
                if _ARABIC_LETTER.search(text):
                    return "numeric"
                return {"dose": "dosage_en", "strength": "strength"}.get(english_kind(text), "numeric")
            return cls
    return None


def numeric_field_of(region: Region, cls: str) -> str | None:
    """The field holding an English dose / strength box's text (Dosage, or Numeric Data if relabelled)."""
    if cls not in ("dosage_en", "strength"):
        return None
    return "Dosage" if "Dosage" in region.fields else "Numeric Data"


# ---------------------------------------------------------------- Urdu meanings

_CHAR_MAP = str.maketrans({
    "ي": "ی",  # Arabic yeh -> Farsi/Urdu yeh
    "ى": "ی",  # alef maksura -> yeh
    "ك": "ک",  # Arabic kaf -> keheh
    "ه": "ہ",  # Arabic heh -> heh goal
    "ة": "ہ",  # teh marbuta -> heh goal
    "ۀ": "ہ",  # heh with yeh above -> heh goal
    "ە": "ہ",  # ae -> heh goal
    "ۂ": "ہ",
    **{chr(0x0660 + i): str(i) for i in range(10)},   # Arabic-Indic digits
    **{chr(0x06F0 + i): str(i) for i in range(10)},   # Urdu digits
})
_DIACRITICS = re.compile("[ً-ٰٟۖ-ۭ​-\u200F\u202A-\u202E\u2066-\u2069﻿]")
_PUNCT = re.compile(r"[+\-/\\,.،؛؟۔:;()\[\]|]")


def normalize_urdu(text: str) -> str:
    t = _DIACRITICS.sub("", text.translate(_CHAR_MAP))
    t = _PUNCT.sub(" ", t)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"دو ?پ[ہھ]ر", "دوپہر", t)          # "دو پہر", "دوپھر" -> دوپہر
    return t


def _w(word: str) -> str:
    """Regex for a whole Urdu word (not part of a longer word)."""
    return rf"(?<![{_ARABIC}]){word}(?![{_ARABIC}])"


_NUMBER_WORDS = "ایک|دو|تین|چار|پانچ|چھ|سات|آدھی|آدھا|آدھ|نصف|ڈیڑھ"
_UNIT_WORDS = "گولی|گولیاں|گولیوں|چمچ|چمچہ|چمچے|کیپسول|قطرہ|قطرے|ٹیکہ|پڑیا|ساشے"
_MEAL = "کھان[ےا]|ناشت[ےہا]|روٹی"

URDU_RULES: dict[str, re.Pattern] = {
    "morning": re.compile(_w("(?:صبح|سبح|ناشت[ےہا]|نہار)")),
    "noon": re.compile(_w("(?:دوپہر|دپہر)")),
    "evening": re.compile(_w("شام")),
    "night": re.compile(_w("(?:رات|راتوں|راتیں|سونے|سوتے)")),
    # "روز" alone means daily, but "7 روز" is a duration (see "days").
    "daily": re.compile(_w("(?:روزانہ|روزانا|یومیہ)") + r"|(?<!\d)(?<!\d\s)" + _w("روز")
                        + "|" + _w("دن") + r"\s*" + _w("(?:میں|بھر)")),
    "after_meal": re.compile(f"(?:{_MEAL})[^0-9]{{0,20}}بعد"),
    "before_meal": re.compile(f"(?:{_MEAL})[^0-9]{{0,20}}پہلے|" + _w("خالی") + r"\s*" + _w("پیٹ")
                              + "|" + _w("نہار")),
    "continue": re.compile(_w("جاری")),
    # A duration: "5 دن", "دن" on its own, "7 روز" (but "دن میں" is a frequency).
    "days": re.compile(_w("دن") + r"(?!\s*(?:میں|بھر)(?![" + _ARABIC + "]))|"
                       + r"\d\s*" + _w("روز")),
    "weeks_months": re.compile(_w("(?:ہفتہ|ہفتے|ہفتوں|ماہ|مہینہ|مہینے|مہینوں)")),
    "count": re.compile(r"\d|" + _w(f"(?:{_NUMBER_WORDS}|{_UNIT_WORDS})")),
    "as_needed": re.compile(_w("ضرورت")),
}


_FORM_WORDS = re.compile(
    r"^(?:tabs?|tablets?|caps?|capsules?|syp|syr|syrup|inj|injection|susp|suspension|drops?|gel|cream|oint|t|c)\b\.?\s*")
_STRENGTH = re.compile(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|ug|g|gm|ml|iu|%|units?)\b|\b\d+(?:\.\d+)?\s*/\s*\d+(?:\.\d+)?\b")


def normalize_drug_name(text: str) -> tuple[str, str]:
    """Split a written medicine name into (normalised name, strength).

    "Tab. Norvasc-V 5/160" -> ("norvasc v", "5/160"); "Panadol 500mg" -> ("panadol", "500mg").
    """
    t = " ".join(text.lower().split())
    strengths = [m.group(0).replace(" ", "") for m in _STRENGTH.finditer(t)]
    t = _STRENGTH.sub(" ", t)
    t = re.sub(r"[-_/.,:;()+*]", " ", t)
    t = " ".join(t.split())
    for _ in range(2):  # "tab. cap." style double prefixes
        t = _FORM_WORDS.sub("", t)
    return " ".join(t.split()), " ".join(strengths)


# English dose / strength / other, from the text of a box (annotation or reader output).
# Single-digit slots only: "37+0" (weeks of pregnancy) and "15-30" (a range) are not doses.
_DOSE_SLOTS = re.compile(r"(?<![\d/.])[\d½]\s*[+\-x×*]\s*[\d½](?:\s*[+\-x×*]\s*[\d½])?(?![\d/.])")
_BLOOD_PRESSURE = re.compile(r"(?<![\d.])(\d{2,3})\s*/\s*(\d{2,3})(?![\d.])")
_DOSE_FREQ = re.compile(r"\b(?:od|bd|bid|tds|tid|qid|qds|hs|sos|prn|stat)\b")
_DOSE_WORDS = re.compile(r"morning|noon|evening|night|daily|weekly|monthly|after|before|meal|food|empty|continue"
                         r"|\bdays?\b|\bweeks?\b|\bmonths?\b|\bhrs?\b|hourly")
# An amount to take, not a strength: "7ml", "½ tab", "7ml + 7ml + 7ml" (syrups are dosed by volume;
# a syrup's strength is written per volume, "250mg/5ml", which this does not match).
_AMOUNT = r"(?:\d+(?:\.\d+)?|½)\s*(?:ml|cc|tsp|tabs?|caps?)"
_DOSE_AMOUNT = re.compile(rf"^\W*{_AMOUNT}\W*$|(?<![\d/.]){_AMOUNT}\s*\+\s*(?:\d+(?:\.\d+)?|½)")
_DATE = re.compile(r"\d{1,4}\s*[/.\-]\s*\d{1,2}\s*[/.\-]\s*\d{2,4}")
_LONG_DIGITS = re.compile(r"\d{5,}")


def english_kind(text: str) -> str:
    """'dose' (1+0+1, BD, 5 days, 7ml), 'strength' (500mg, 5/60), 'form' (tab, cap) or 'number' (anything else).

    Phone numbers, IDs and dates are always 'number', so they never become dose or strength
    training crops.
    """
    t = " ".join(text.lower().split())
    if not t or _LONG_DIGITS.search(re.sub(r"[\s-]", "", t)) or _DATE.search(t):
        return "number"
    spaced = re.sub(r"([\d½])([a-z])", r"\1 \2", t)   # "1od" (dash dropped in reading) = "1 od"
    if (_DOSE_SLOTS.search(t) or _DOSE_FREQ.search(spaced) or _DOSE_WORDS.search(spaced)
            or _DOSE_AMOUNT.search(t)):
        return "dose"
    if _is_blood_pressure(t):
        return "number"
    if _STRENGTH.search(t):
        return "strength"
    letters = re.sub(r"[^a-z]+", " ", t).strip()
    if letters and not re.search(r"\d", t) and not _FORM_WORDS.sub("", _FORM_WORDS.sub("", letters)).strip():
        return "form"
    return "number"


def _is_blood_pressure(t: str) -> bool:
    """'120/80' and the like (no unit): a vital sign, not a strength such as '5/80' or '50/500'."""
    if re.search(r"mg|mcg|ml|iu|%", t):
        return False
    return any(80 <= int(a) <= 250 and 40 <= int(b) <= 150 for a, b in _BLOOD_PRESSURE.findall(t))


def clean_strength(text: str) -> str:
    """'(500 mg)' -> '500mg'; '' if the text holds no strength."""
    t = " ".join(text.lower().split())
    if _is_blood_pressure(t):
        return ""
    found = [m.group(0).replace(" ", "") for m in _STRENGTH.finditer(t)]
    return " ".join(found)


def urdu_meanings(text: str) -> list[str]:
    """Meaning labels for an Urdu dosage text, in URDU_LABELS order (may be empty)."""
    t = normalize_urdu(text)
    return [label for label in URDU_LABELS if URDU_RULES[label].search(t)]
