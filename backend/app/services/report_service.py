import uuid
import logging

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.models.medical_report import MedicalReport
from app.models.patient import Patient
from app.models.user import User
from app.services.encryption_service import encrypt_file, sha256_hash, decrypt_file
from app.services.storage_service import upload_file, delete_file
from app.services.notification_service import create_notification
from app.services.ocr_service import run_ocr
from app.services import prescription_service as prescriptions
from app.services import record_check, record_status, upload_guard
from app.config import settings

logger = logging.getLogger(__name__)

ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "image/jpeg",
    "image/png",
    "image/tiff",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",  # .docx
    "application/msword",  # .doc
}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB


def upload_report(file: UploadFile, report_type: str, current_user: User, db: Session) -> MedicalReport:
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only PDF, JPEG, PNG, TIFF, DOC, and DOCX files are allowed")

    patient = db.query(Patient).filter(Patient.user_id == current_user.id).first()
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")

    upload_guard.check_daily_limit(db, patient_id=patient.id)
    file_bytes = upload_guard.read_limited(file, MAX_FILE_SIZE)
    kind = upload_guard.verify_file_type(file_bytes, file.content_type, file.filename)
    upload_guard.check_image_size(file_bytes, kind)

    file_hash = sha256_hash(file_bytes)

    duplicate = db.query(MedicalReport).filter(
        MedicalReport.patient_id == patient.id,
        MedicalReport.file_hash_sha256 == file_hash,
    ).first()
    if duplicate:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This file has already been uploaded")

    encrypted_bytes, key_ref = encrypt_file(file_bytes)

    report_id = uuid.uuid4()
    storage_path = f"{patient.id}/{report_id}.enc"

    try:
        file_url = upload_file(encrypted_bytes, storage_path, content_type=file.content_type)
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Storage upload failed: {str(e)}")

    check = settings.RECORD_CHECK_ENABLED
    is_prescription = prescriptions.is_prescription(report_type)
    report = MedicalReport(
        id=report_id,
        patient_id=patient.id,
        original_filename=file.filename,
        report_type=report_type,
        file_url=file_url,
        encryption_key_ref=key_ref,
        file_hash_sha256=file_hash,
        upload_source="patient",
        is_approved=True,
        # A prescription is recorded once the models have read it and found medicines.
        record_check=record_status.CHECKING if check and is_prescription else None,
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    if not check:
        # Checking is off: record the upload straight away (never blocks the upload).
        record_check.anchor(report, db)

    # Handwritten prescriptions go to the prescription models (read in the background);
    # everything else to the printed-report OCR, on the original (unencrypted) file bytes.
    ocr_result = None
    try:
        if is_prescription:
            prescriptions.queue(report, db)
        else:
            ocr_result = run_ocr(report, file_bytes, db)
    except Exception:
        logger.exception("Unexpected OCR failure for report %s", report.id)

    # Only a file that looks like a medical record goes on the blockchain; the rest is kept
    # privately until the patient confirms it. A failed OCR counts as "could not tell".
    if check and not is_prescription:
        try:
            record_check.settle_text_report(report, ocr_result, db)
        except Exception:
            logger.exception("Record check failed for report %s", report.id)

    # Notify patient of successful upload
    try:
        create_notification(
            db,
            recipient_id=current_user.id,
            notification_type="report_uploaded",
            message=f"Your report '{file.filename}' has been uploaded and encrypted successfully.",
            link=f"/patient/reports/{report.id}",
        )
    except Exception:
        pass

    return report


def get_my_reports(current_user: User, db: Session) -> list[MedicalReport]:
    patient = db.query(Patient).filter(Patient.user_id == current_user.id).first()
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")

    return db.query(MedicalReport).filter(MedicalReport.patient_id == patient.id).order_by(
        MedicalReport.uploaded_at.desc()
    ).all()
