"""Deciding whether an upload looks like a medical record before it is written to the blockchain.

The blockchain stores a fingerprint of the file, so anything written to it stays there. This check
keeps pictures of cats and unrelated documents off it. It only reads what OCR already extracted, so
it adds no model and no cost. It is a sanity check and not proof of authenticity: a made-up report
that uses medical words passes.

A file that fails is not rejected. It is stored (encrypted) and usable, but not recorded on the
blockchain until the patient confirms that it is a medical record.
"""
import logging
import re

from sqlalchemy.orm import Session

from app.config import settings
from app.models.medical_report import MedicalReport
from app.services import record_status as status
from app.services.blockchain_service import log_event as blockchain_log

logger = logging.getLogger(__name__)

MIN_WORDS = 8  # a page of real text, not a stray caption

# Words that appear in lab reports, prescriptions, scan reports and discharge notes, but rarely
# elsewhere. Matched as whole words, case-insensitive; each counts once.
MEDICAL_TERMS = frozenset("""
patient diagnosis diagnoses hospital clinic physician consultant prescription tablet tablets capsule capsules
syrup injection dosage medication medicine medicines treatment prognosis symptoms complaint complaints
pathology laboratory haematology hematology biochemistry microbiology radiology serology histopathology
specimen haemoglobin hemoglobin glucose cholesterol triglycerides creatinine urea bilirubin
platelet platelets leucocytes leukocytes wbc rbc hba1c tsh ferritin electrolytes sodium potassium albumin
urinalysis cbc hematocrit haematocrit
impression findings radiograph ultrasound sonography mri ct echocardiography ecg ekg mammography
chest abdomen thorax lumbar cardiac pulmonary renal hepatic
admission discharge ward surgery operative prescribed advised follow-up followup referral
bp pulse temperature spo2 mg ml mcg tds qid
investigation investigations
""".split())

# Types for which at least one lab value must have been found.
LAB_VALUE_TYPES = {"blood test", "blood_test"}

_WORD = re.compile(r"[a-z0-9][a-z0-9\-]*")


def medical_terms_in(text: str | None) -> set[str]:
    """The distinct medical terms that appear in the text."""
    return {w for w in _WORD.findall((text or "").lower()) if w in MEDICAL_TERMS}


def has_text(text: str | None) -> bool:
    return len((text or "").split()) >= MIN_WORDS


def looks_like_record(report: MedicalReport, ocr_result) -> bool:
    """For a report that is read as text (labs, scans with printed reports, letters, Word files)."""
    text = getattr(ocr_result, "extracted_text", None) if ocr_result is not None else None
    if not has_text(text):
        return False
    if len(medical_terms_in(text)) < settings.RECORD_CHECK_MIN_TERMS:
        return False
    if (report.report_type or "").strip().lower() in LAB_VALUE_TYPES:
        return bool(report.lab_results) or bool(getattr(ocr_result, "structured_data", None))
    return True


def prescription_has_medicines(reading) -> bool:
    return bool(reading is not None and reading.status in ("unverified", "verified") and reading.items)


def anchor(report: MedicalReport, db: Session) -> None:
    """Write the upload event to the blockchain. Never raises: the upload must not fail over it."""
    try:
        blockchain_log(report.id, report.file_hash_sha256, "upload", db)
    except Exception:
        logger.exception("Could not log upload of report %s to the blockchain", report.id)


def settle_text_report(report: MedicalReport, ocr_result, db: Session) -> None:
    """After OCR: record the upload when it passes, otherwise hold it for the patient to confirm."""
    if looks_like_record(report, ocr_result):
        report.record_check = status.PASSED
        db.commit()
        anchor(report, db)
    else:
        report.record_check = status.NEEDS_CONFIRMATION
        db.commit()


def settle_prescription(report: MedicalReport, reading, db: Session) -> None:
    """When a prescription has been read (or could not be): record it if medicines were found.
    Only acts on reports that are being held; a patient-confirmed one is already recorded."""
    if report.record_check not in status.HELD:
        return
    if prescription_has_medicines(reading):
        report.record_check = status.PASSED
        db.commit()
        anchor(report, db)
    else:
        report.record_check = status.NEEDS_CONFIRMATION
        db.commit()


def confirm(report: MedicalReport, db: Session) -> None:
    """The patient says this is a medical record: record it on the blockchain."""
    report.record_check = status.PATIENT_CONFIRMED
    db.commit()
    anchor(report, db)
