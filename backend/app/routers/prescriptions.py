"""Handwritten prescriptions: the patient sees and corrects what was read; a doctor verifies it."""
import json
import uuid
from pathlib import Path

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.jwt import get_current_user
from app.dependencies.rbac import require_role
from app.models.doctor import Doctor
from app.models.medical_report import MedicalReport
from app.models.patient import Patient
from app.models.user import User
from app.services import prescription_service as prescriptions
from app.services.access_request_service import check_doctor_has_access, has_consented_access
from app.services.audit_service import log_action

router = APIRouter(prefix="/prescriptions", tags=["Prescriptions"])

ACCURACY_FILE = Path(__file__).resolve().parents[1] / "services" / "rx_ocr" / "accuracy.json"


def _uuid(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")


def _page_response(report: MedicalReport) -> Response:
    try:
        data = prescriptions.page_jpeg(report)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    return Response(content=data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=300"})


def _items_from_body(body: dict) -> list:
    items = body.get("items") if isinstance(body, dict) else None
    if items is None:
        raise HTTPException(status_code=422, detail="Send {\"items\": [...]}")
    return items


# ---------------------------------------------------------------- shared

@router.get("/accuracy")
def accuracy(current_user: User = Depends(get_current_user)):
    """How accurately the models read prescriptions from doctors they never saw (measured offline)."""
    data = json.loads(ACCURACY_FILE.read_text(encoding="utf-8"))
    data["models"] = prescriptions.model_status() if current_user.role == "admin" else None
    return data


# ---------------------------------------------------------------- patient

def _patient_report(report_id: str, user: User, db: Session) -> MedicalReport:
    patient = db.query(Patient).filter(Patient.user_id == user.id).first()
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")
    report = db.query(MedicalReport).filter(
        MedicalReport.id == _uuid(report_id), MedicalReport.patient_id == patient.id).first()
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    return report


@router.get("/my/{report_id}")
def my_prescription(report_id: str, current_user: User = Depends(require_role(["patient"])),
                    db: Session = Depends(get_db)):
    report = _patient_report(report_id, current_user, db)
    return prescriptions.serialize(prescriptions.get_reading(report, db))


@router.get("/my/{report_id}/page")
def my_prescription_page(report_id: str, current_user: User = Depends(require_role(["patient"])),
                         db: Session = Depends(get_db)):
    report = _patient_report(report_id, current_user, db)
    prescriptions.get_reading(report, db)
    return _page_response(report)


@router.patch("/my/{report_id}")
def correct_my_prescription(report_id: str, request: Request, body: dict = Body(...),
                            current_user: User = Depends(require_role(["patient"])),
                            db: Session = Depends(get_db)):
    """The patient corrects the medicines. The result stays unverified until a doctor checks it."""
    report = _patient_report(report_id, current_user, db)
    reading = prescriptions.apply_corrections(prescriptions.get_reading(report, db), _items_from_body(body),
                                              current_user, db)
    log_action(db, action="prescription_corrected", performed_by=current_user.id, entity_type="medical_report",
               entity_id=report.id, details={"by": "patient", "items": len(reading.items or [])}, request=request)
    return prescriptions.serialize(reading)


@router.post("/my/{report_id}/retry")
def retry_my_prescription(report_id: str, current_user: User = Depends(require_role(["patient"])),
                          db: Session = Depends(get_db)):
    report = _patient_report(report_id, current_user, db)
    reading = prescriptions.get_reading(report, db)
    prescriptions.retry(reading, db)
    return prescriptions.serialize(reading)


# ---------------------------------------------------------------- doctor

def _doctor_report(patient_id: str, report_id: str, user: User, db: Session,
                   write: bool = False) -> tuple[Doctor, MedicalReport]:
    """Emergency access may read a prescription; correcting or verifying it needs the patient's consent."""
    doctor = db.query(Doctor).filter(Doctor.user_id == user.id).first()
    if not doctor:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor profile not found")
    if not doctor.is_verified:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Your account is not verified yet")
    report = db.query(MedicalReport).filter(
        MedicalReport.id == _uuid(report_id), MedicalReport.patient_id == _uuid(patient_id)).first()
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    if not check_doctor_has_access(doctor, report.id, db):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have access to this report")
    if write and not has_consented_access(doctor.id, report.patient_id, db):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Emergency access is read-only: the patient must grant access before you correct or verify")
    return doctor, report


@router.get("/patients/{patient_id}/{report_id}")
def patient_prescription(patient_id: str, report_id: str,
                         current_user: User = Depends(require_role(["doctor"])), db: Session = Depends(get_db)):
    _, report = _doctor_report(patient_id, report_id, current_user, db)
    return prescriptions.serialize(prescriptions.get_reading(report, db))


@router.get("/patients/{patient_id}/{report_id}/page")
def patient_prescription_page(patient_id: str, report_id: str,
                              current_user: User = Depends(require_role(["doctor"])), db: Session = Depends(get_db)):
    _, report = _doctor_report(patient_id, report_id, current_user, db)
    prescriptions.get_reading(report, db)
    return _page_response(report)


@router.patch("/patients/{patient_id}/{report_id}")
def correct_patient_prescription(patient_id: str, report_id: str, request: Request, body: dict = Body(...),
                                 current_user: User = Depends(require_role(["doctor"])),
                                 db: Session = Depends(get_db)):
    _, report = _doctor_report(patient_id, report_id, current_user, db, write=True)
    reading = prescriptions.apply_corrections(prescriptions.get_reading(report, db), _items_from_body(body),
                                              current_user, db)
    log_action(db, action="prescription_corrected", performed_by=current_user.id, entity_type="medical_report",
               entity_id=report.id, details={"by": "doctor", "items": len(reading.items or [])}, request=request)
    return prescriptions.serialize(reading)


@router.post("/patients/{patient_id}/{report_id}/verify")
def verify_patient_prescription(patient_id: str, report_id: str, request: Request,
                                current_user: User = Depends(require_role(["doctor"])),
                                db: Session = Depends(get_db)):
    """A doctor confirms the medicines and doses are correct."""
    _, report = _doctor_report(patient_id, report_id, current_user, db, write=True)
    reading = prescriptions.verify(prescriptions.get_reading(report, db), current_user, db)
    log_action(db, action="prescription_verified", performed_by=current_user.id, entity_type="medical_report",
               entity_id=report.id, details={"items": sum(not it.get("removed") for it in reading.items or [])},
               request=request)
    return prescriptions.serialize(reading)
