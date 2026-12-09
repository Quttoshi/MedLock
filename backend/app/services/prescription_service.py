"""Reading handwritten prescriptions, and their correction and verification by people.

Flow:
  upload (report type "prescription")  ->  PrescriptionReading(status=pending)
  background thread / periodic job     ->  models read the page  ->  status=unverified
  patient                              ->  may correct the items (stays unverified)
  doctor with access                   ->  may correct, then verifies  ->  status=verified

The models only suggest: nothing is "verified" until a doctor says so, and a later correction by the
patient makes it unverified again.
"""
from __future__ import annotations

import io
import logging
import threading
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import HTTPException, status
from PIL import Image, ImageOps
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.config import settings
from app.models.medical_report import MedicalReport
from app.models.prescription import PrescriptionReading
from app.models.user import User
from app.services.encryption_service import decrypt_file
from app.services.rx_ocr.bhcp_common import URDU_LABELS, normalize_drug_name
from app.services.storage_service import download_file

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parents[2]
STALE_PROCESSING_AFTER = timedelta(minutes=10)
PAGE_MAX_SIDE = 2048   # rx_pipeline.MAX_SIDE: the models see pages at most this big
MAX_ITEMS = 40
TEXT_LIMITS = {"name": 120, "strength": 60, "dose_text": 200, "note": 300}

# Human-readable meanings, shared with the frontend through the API.
SCHEDULE_LABELS = {
    "morning": "Morning", "noon": "Noon", "evening": "Evening", "night": "Night", "daily": "Daily",
    "after_meal": "After meals", "before_meal": "Before meals", "continue": "Continue",
    "days": "For some days", "weeks_months": "For weeks/months", "count": "Dose count given",
    "as_needed": "When needed",
}


def is_prescription(report_type: str | None) -> bool:
    """Patients upload "Prescription" and medical centres "prescription"; compare without case."""
    return (report_type or "").strip().lower() == "prescription"


# ---------------------------------------------------------------- models (loaded once, lazily)

_pipeline = None
_pipeline_error: str | None = None
_pipeline_lock = threading.Lock()


def models_dir() -> Path:
    path = Path(settings.RX_MODELS_DIR)
    return path if path.is_absolute() else BACKEND_DIR / path


def _load_pipeline():
    """Load the three models once. Returns (pipeline, None) or (None, reason)."""
    global _pipeline, _pipeline_error
    with _pipeline_lock:
        if _pipeline is not None or _pipeline_error is not None:
            return _pipeline, _pipeline_error
        if not settings.RX_ENABLED:
            _pipeline_error = "Prescription reading is turned off (RX_ENABLED=false)."
            return None, _pipeline_error
        root = models_dir()
        needed = [root / "detector.pt", root / "reader" / "model.safetensors", root / "urdu.pt"]
        missing = [str(p.relative_to(root)) for p in needed if not p.exists()]
        if missing:
            _pipeline_error = f"Prescription models are not installed (missing in {root}: {', '.join(missing)})."
            return None, _pipeline_error
        try:
            from app.services.rx_ocr.rx_pipeline import RxPipeline
            drugs = root / "drug_names.csv"
            _pipeline = RxPipeline.load(
                detector=root / "detector.pt", reader=root / "reader", urdu=root / "urdu.pt",
                drugs=drugs if drugs.exists() else None, device=settings.RX_DEVICE or None,
            )
            if settings.RX_TEXT_BOX_MIN_CONF >= 0:
                _pipeline.text_box_min_conf = settings.RX_TEXT_BOX_MIN_CONF
            logger.info("Prescription models loaded from %s", root)
            learned = _learn_from_verified(_pipeline)
            if learned:
                logger.info("Added %d doctor-verified medicine names to the drug list", learned)
        except ImportError as exc:
            _pipeline_error = f"Prescription reading needs torch, transformers and ultralytics ({exc})."
        except Exception as exc:  # a broken model file must not break uploads
            logger.exception("Could not load prescription models")
            _pipeline_error = f"Prescription models could not be loaded: {exc}"
        return _pipeline, _pipeline_error


def verified_names(items: list | None):
    """(list name, display name) for each kept medicine in a verified prescription."""
    for it in items or []:
        if it.get("removed"):
            continue
        raw = " ".join(str(it.get("name") or "").split())
        name = normalize_drug_name(raw)[0]
        if sum(c.isalpha() for c in name) >= 3:
            yield name, raw if raw.lower() == name else name.title()


def learn_names(items: list | None, pipeline=None) -> int:
    """Add the medicine names a doctor confirmed to the drug list, so the next prescription with the
    same medicine is matched. Returns how many names were new."""
    drugs = getattr(pipeline or _pipeline, "drugs", None)
    if drugs is None:
        return 0
    return sum(drugs.add(name, display) for name, display in verified_names(items))


def _learn_from_verified(pipeline) -> int:
    """At start-up: names from every prescription doctors have verified so far."""
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        rows = db.query(PrescriptionReading.items).filter(PrescriptionReading.status == "verified").all()
        return sum(learn_names(items, pipeline) for (items,) in rows)
    except Exception:   # the drug list still works without them
        logger.warning("Could not load doctor-verified medicine names", exc_info=True)
        return 0
    finally:
        db.close()


def warm_up() -> None:
    """Load the models in a background thread when the server starts (only if they are installed)."""
    if settings.RX_ENABLED and (models_dir() / "detector.pt").exists():
        threading.Thread(target=_load_pipeline, daemon=True, name="rx-warm-up").start()


def model_status() -> dict:
    pipeline, error = _load_pipeline()
    return {"available": pipeline is not None, "error": error}


# ---------------------------------------------------------------- page image

def render_page(file_bytes: bytes, filename: str) -> Image.Image:
    """First page as an RGB image, rotated by EXIF and scaled like the model input.
    Box coordinates in a reading refer to this image (same steps as rx_pipeline.prepare_page)."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == "pdf":
        from pdf2image import convert_from_bytes
        pages = convert_from_bytes(file_bytes, dpi=200, first_page=1, last_page=1,
                                   poppler_path=settings.POPPLER_PATH or None)
        if not pages:
            raise ValueError("The PDF has no pages.")
        image = pages[0]
    elif ext in ("jpg", "jpeg", "png", "tif", "tiff", "bmp", "webp"):
        image = Image.open(io.BytesIO(file_bytes))
    else:
        raise ValueError("Only images and PDFs can be read as handwritten prescriptions.")
    image = ImageOps.exif_transpose(image).convert("RGB")
    scale = min(1.0, PAGE_MAX_SIDE / max(image.size))
    if scale < 1.0:
        image = image.resize((round(image.width * scale), round(image.height * scale)), Image.LANCZOS)
    return image


def report_bytes(report: MedicalReport) -> bytes:
    return decrypt_file(download_file(report.file_url), report.encryption_key_ref)


def page_jpeg(report: MedicalReport) -> bytes:
    buf = io.BytesIO()
    render_page(report_bytes(report), report.original_filename).save(buf, format="JPEG", quality=85)
    return buf.getvalue()


# ---------------------------------------------------------------- reading

# Measured on the 181 test pages (longest side of the image): under 1200 px, 24% of medicine names were
# read correctly; from 1200 px, 37%. The one page under 800 px got none right.
LOW_RESOLUTION_PX = 1200
VERY_LOW_RESOLUTION_PX = 800


def quality_warnings(page_size: tuple[int, int], output: dict) -> list[dict]:
    """Plain-language warnings about the image or the result, shown above the medicines."""
    warnings = []
    side = max(page_size)
    if side < VERY_LOW_RESOLUTION_PX:
        warnings.append({"code": "very_low_resolution", "message": (
            f"The image is very small ({page_size[0]}×{page_size[1]} pixels), so the handwriting is hard to read. "
            "Please upload a clearer, larger photo of the prescription.")})
    elif side < LOW_RESOLUTION_PX:
        warnings.append({"code": "low_resolution", "message": (
            f"The image resolution is low ({page_size[0]}×{page_size[1]} pixels); reading may be less accurate. "
            "A photo at least 1200 pixels on its longest side works better.")})
    if not output.get("items"):
        warnings.append({"code": "no_medicines", "message": (
            "No medicine names were found. The models read handwritten prescriptions; a typed or printed "
            "prescription, or a different kind of document, may not be recognised. You can add the medicines by hand.")})
    return warnings


def items_from_output(output: dict) -> list[dict]:
    """The editable working copy: one entry per medicine, with the model's suggestion filled in."""
    items = []
    for n, it in enumerate(output.get("items", []), 1):
        med = it["medicine"]
        en_doses = [d.get("text") for d in it.get("doses", []) if d.get("lang") == "en" and d.get("text")]
        items.append({
            "id": f"m{n}",
            "source": "ocr",
            "name": med.get("match") or med.get("text") or "",
            "read_text": med.get("text") or "",
            "suggestion": med.get("match"),
            "match_score": med.get("match_score"),
            "strength": med.get("strength") or "",
            "schedule": list(it.get("schedule", [])),
            "dose_text": "; ".join(en_doses),
            "note": "",
            "removed": False,
            "box": med.get("box"),
            "dose_boxes": [d.get("box") for d in it.get("doses", [])],
            "urdu_dose": any(d.get("lang") == "ur" for d in it.get("doses", [])),
            "confidence": it.get("confidence"),
            "needs_review": it.get("needs_review", True),
            "reasons": it.get("reasons", []),
        })
    return items


def queue(report: MedicalReport, db: Session) -> PrescriptionReading:
    """Create the reading for a new prescription upload and start reading it in the background."""
    reading = PrescriptionReading(report_id=report.id, status="pending")
    db.add(reading)
    db.commit()
    db.refresh(reading)
    threading.Thread(target=_process_in_new_session, args=(reading.id,), daemon=True).start()
    return reading


def _process_in_new_session(reading_id) -> None:
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        process_reading(reading_id, db)
    except Exception:
        logger.exception("Prescription reading %s failed", reading_id)
    finally:
        db.close()


def _claim(reading_id, db: Session) -> bool:
    """Atomically move pending -> processing, so a page is never read twice at once."""
    result = db.execute(
        update(PrescriptionReading)
        .where(PrescriptionReading.id == reading_id, PrescriptionReading.status == "pending")
        .values(status="processing", processing_started_at=datetime.utcnow(),
                processing_attempts=PrescriptionReading.processing_attempts + 1)
    )
    db.commit()
    return result.rowcount == 1


def process_reading(reading_id, db: Session) -> None:
    if not _claim(reading_id, db):
        return
    reading = db.query(PrescriptionReading).filter(PrescriptionReading.id == reading_id).first()
    report = reading.medical_report
    pipeline, error = _load_pipeline()
    if pipeline is None:
        _fail(reading, error, db)
        return
    try:
        page = render_page(report_bytes(report), report.original_filename)
        output = pipeline.read(page)
    except Exception as exc:
        logger.exception("Could not read prescription %s", report.id)
        if reading.processing_attempts >= settings.RX_MAX_PROCESSING_ATTEMPTS:
            _fail(reading, f"The prescription could not be read: {exc}", db)
        else:
            reading.status = "pending"   # the periodic job tries again
            db.commit()
        return
    output["warnings"] = quality_warnings(page.size, output)
    reading.model_output = output
    reading.model_version = output.get("models", {}).get("reader")
    reading.items = items_from_output(output)
    reading.page_size = output.get("page_size")
    reading.status = "unverified"
    reading.error_message = None
    reading.processed_at = datetime.utcnow()
    db.commit()
    _settle_record_check(reading, db)


def _fail(reading: PrescriptionReading, message: str | None, db: Session) -> None:
    reading.status = "failed"
    reading.error_message = message
    reading.processed_at = datetime.utcnow()
    db.commit()
    _settle_record_check(reading, db)


def _settle_record_check(reading: PrescriptionReading, db: Session) -> None:
    """A prescription goes on the blockchain once medicines were found in it; otherwise it is
    held for the patient to confirm. Never fails the reading."""
    try:
        from app.services import record_check
        record_check.settle_prescription(reading.medical_report, reading, db)
    except Exception:
        logger.exception("Record check failed for prescription %s", reading.report_id)


def process_pending_prescriptions(db: Session) -> int:
    """Periodic job: read prescriptions still waiting, including interrupted ones."""
    stale = datetime.utcnow() - STALE_PROCESSING_AFTER
    db.execute(
        update(PrescriptionReading)
        .where(PrescriptionReading.status == "processing", PrescriptionReading.processing_started_at < stale)
        .values(status="pending")
    )
    db.commit()
    ids = [row.id for row in db.query(PrescriptionReading.id).filter(
        PrescriptionReading.status == "pending",
        PrescriptionReading.processing_attempts < settings.RX_MAX_PROCESSING_ATTEMPTS,
    ).all()]
    for reading_id in ids:
        process_reading(reading_id, db)
    return len(ids)


def retry(reading: PrescriptionReading, db: Session) -> None:
    """Read a failed prescription again (e.g. after the models were installed)."""
    global _pipeline_error
    if reading.status not in ("failed", "pending"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This prescription has already been read")
    with _pipeline_lock:
        if _pipeline is None:
            _pipeline_error = None   # look for the models again
    reading.status, reading.processing_attempts, reading.error_message = "pending", 0, None
    db.commit()
    threading.Thread(target=_process_in_new_session, args=(reading.id,), daemon=True).start()


# ---------------------------------------------------------------- corrections and verification

def _clean_item(raw: dict, existing: dict | None) -> dict:
    if not isinstance(raw, dict):
        raise HTTPException(status_code=422, detail="Each medicine must be an object")
    item = dict(existing) if existing else {
        "id": f"u{uuid.uuid4().hex[:8]}", "source": "added", "read_text": "", "suggestion": None,
        "match_score": None, "box": None, "dose_boxes": [], "urdu_dose": False, "confidence": None,
        "needs_review": False, "reasons": [],
    }
    for key, limit in TEXT_LIMITS.items():
        if key in raw:
            value = raw[key]
            if value is None:
                value = ""
            if not isinstance(value, str):
                raise HTTPException(status_code=422, detail=f"'{key}' must be text")
            item[key] = value.strip()[:limit]
    if "schedule" in raw:
        schedule = raw["schedule"]
        if not isinstance(schedule, list) or any(s not in URDU_LABELS for s in schedule):
            raise HTTPException(status_code=422, detail=f"'schedule' must be a list of: {', '.join(URDU_LABELS)}")
        item["schedule"] = [s for s in URDU_LABELS if s in schedule]
    if "removed" in raw:
        item["removed"] = bool(raw["removed"])
    item.setdefault("schedule", [])
    item.setdefault("removed", False)
    for key in TEXT_LIMITS:
        item.setdefault(key, "")
    if not item["removed"] and not item["name"]:
        raise HTTPException(status_code=422, detail="Every medicine needs a name (or mark it removed)")
    return item


def apply_corrections(reading: PrescriptionReading, items: list, user: User, db: Session) -> PrescriptionReading:
    """Replace the working items with corrected ones. Model fields (boxes, read text) are kept by id."""
    if reading.status not in ("unverified", "verified"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This prescription has not been read yet")
    if not isinstance(items, list) or len(items) > MAX_ITEMS:
        raise HTTPException(status_code=422, detail=f"Send a list of at most {MAX_ITEMS} medicines")
    by_id = {it["id"]: it for it in (reading.items or [])}
    cleaned = []
    for raw in items:
        existing = by_id.get(raw.get("id")) if isinstance(raw, dict) else None
        cleaned.append(_clean_item(raw, existing))
    reading.items = cleaned
    reading.edited_by_user_id, reading.edited_at = user.id, datetime.utcnow()
    # Any change after verification needs a doctor to look again.
    reading.status = "unverified"
    reading.verified_by_user_id, reading.verified_at = None, None
    db.commit()
    db.refresh(reading)
    return reading


def verify(reading: PrescriptionReading, doctor_user: User, db: Session) -> PrescriptionReading:
    if reading.status != "unverified":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="Only a read, unverified prescription can be verified")
    if not any(not it.get("removed") for it in (reading.items or [])):
        raise HTTPException(status_code=422, detail="There are no medicines to verify")
    reading.status = "verified"
    reading.verified_by_user_id, reading.verified_at = doctor_user.id, datetime.utcnow()
    db.commit()
    db.refresh(reading)
    learn_names(reading.items)
    return reading


def get_reading(report: MedicalReport, db: Session) -> PrescriptionReading:
    reading = db.query(PrescriptionReading).filter(PrescriptionReading.report_id == report.id).first()
    if not reading:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This report is not a handwritten prescription")
    return reading


def serialize(reading: PrescriptionReading) -> dict:
    verifier = reading.verified_by
    return {
        "report_id": str(reading.report_id),
        "status": reading.status,
        "error_message": reading.error_message,
        "items": reading.items or [],
        "unlinked_doses": (reading.model_output or {}).get("unlinked_doses", []),
        "warnings": (reading.model_output or {}).get("warnings", []),
        "page_size": reading.page_size,
        "model_version": reading.model_version,
        "processed_at": reading.processed_at,
        "edited_at": reading.edited_at,
        "verified_at": reading.verified_at,
        "verified_by": verifier.full_name if verifier else None,
        "schedule_labels": SCHEDULE_LABELS,
    }
