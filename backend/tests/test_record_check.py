import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from app.config import settings
from app.models.medical_report import MedicalReport
from app.models.patient import Patient
from app.routers import reports as reports_router
from app.services import blockchain_service, record_check, record_status as rs, report_service

BLOOD_TEXT = (
    "Chughtai Lab Haematology Report Patient Name Ali Khan Specimen Blood "
    "Haemoglobin 13.2 g/dL Reference 13.0 - 17.0 Glucose 92 mg/dL Creatinine 0.9 mg/dL"
)
XRAY_TEXT = "Radiology Department Chest X-ray PA view Findings: lungs are clear. Impression: normal chest radiograph."
LETTER_TEXT = "Dear landlord, I am writing to confirm that the rent for the flat will be paid on the first of the month."
PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF"


def ocr(text, structured=None):
    return SimpleNamespace(extracted_text=text, structured_data=structured or [])


def report(report_type="Blood Test", lab_results=None, record=None):
    return SimpleNamespace(
        id=uuid.uuid4(), report_type=report_type, lab_results=lab_results or [], record_check=record,
        file_hash_sha256="ab" * 32, original_filename="r.pdf",
    )


class TestRules:
    def test_blood_test_with_lab_values_passes(self):
        assert record_check.looks_like_record(report("Blood Test", lab_results=[object()]), ocr(BLOOD_TEXT))

    def test_blood_test_without_any_lab_value_is_held(self):
        assert not record_check.looks_like_record(report("Blood Test"), ocr(BLOOD_TEXT))

    def test_blood_test_values_found_by_ocr_count(self):
        assert record_check.looks_like_record(report("Blood Test"), ocr(BLOOD_TEXT, [{"test_name": "Hb"}]))

    def test_scan_report_with_printed_findings_passes(self):
        assert record_check.looks_like_record(report("X-Ray"), ocr(XRAY_TEXT))
        assert record_check.looks_like_record(report("MRI Scan"), ocr(XRAY_TEXT))

    def test_photo_with_no_text_is_held(self):
        for kind in ("X-Ray", "MRI Scan", "Blood Test", "Other"):
            assert not record_check.looks_like_record(report(kind), ocr(""))

    def test_unrelated_document_is_held(self):
        assert not record_check.looks_like_record(report("Other"), ocr(LETTER_TEXT))

    def test_a_few_words_of_text_is_held(self):
        assert not record_check.looks_like_record(report("Other"), ocr("patient blood sugar"))

    def test_failed_ocr_is_held(self):
        assert not record_check.looks_like_record(report("Other"), None)

    def test_terms_are_counted_once_each(self):
        assert record_check.medical_terms_in("Glucose glucose GLUCOSE and a cat") == {"glucose"}

    def test_threshold_comes_from_settings(self, monkeypatch):
        monkeypatch.setattr(settings, "RECORD_CHECK_MIN_TERMS", 50)
        assert not record_check.looks_like_record(report("Other"), ocr(XRAY_TEXT))

    def test_prescription_needs_medicines(self):
        read = SimpleNamespace(status="unverified", items=[{"name": "Panadol"}])
        assert record_check.prescription_has_medicines(read)
        assert not record_check.prescription_has_medicines(SimpleNamespace(status="unverified", items=[]))
        assert not record_check.prescription_has_medicines(SimpleNamespace(status="failed", items=[{"name": "x"}]))
        assert not record_check.prescription_has_medicines(None)


# ── Upload flow ───────────────────────────────────────────────────────────────

def _db(patient):
    reports = MagicMock()
    reports.filter.return_value.first.return_value = None            # no duplicate
    reports.filter.return_value.filter.return_value.count.return_value = 0  # daily limit
    patients = MagicMock()
    patients.filter.return_value.first.return_value = patient
    db = MagicMock()
    db.query.side_effect = lambda model: patients if model is Patient else reports
    return db


@pytest.fixture
def upload(monkeypatch):
    events = SimpleNamespace(order=[], queued=[])
    monkeypatch.setattr(settings, "RECORD_CHECK_ENABLED", True)
    monkeypatch.setattr(report_service, "upload_file", lambda data, path, content_type=None: path)
    monkeypatch.setattr(report_service, "create_notification", lambda *a, **k: None)
    monkeypatch.setattr(record_check, "blockchain_log", lambda *a, **k: events.order.append("chain"))
    monkeypatch.setattr(report_service.prescriptions, "queue", lambda r, db: events.queued.append(r.id))
    patient = SimpleNamespace(id=uuid.uuid4())
    user = SimpleNamespace(id=uuid.uuid4())

    def run(report_type, ocr_result, ocr_error=None):
        def fake_ocr(rep, data, db):
            events.order.append("ocr")
            if ocr_error:
                raise ocr_error
            return ocr_result
        monkeypatch.setattr(report_service, "run_ocr", fake_ocr)
        file = SimpleNamespace(
            file=__import__("io").BytesIO(PDF), filename="r.pdf", content_type="application/pdf",
        )
        return report_service.upload_report(file, report_type, user, _db(patient))

    return SimpleNamespace(run=run, events=events)


class TestUploadFlow:
    def test_a_medical_record_is_written_to_the_chain_after_it_is_read(self, upload):
        rep = upload.run("X-Ray", ocr(XRAY_TEXT))
        assert upload.events.order == ["ocr", "chain"]
        assert rep.record_check == rs.PASSED

    def test_something_else_is_stored_but_not_written_to_the_chain(self, upload):
        rep = upload.run("MRI Scan", ocr(""))
        assert upload.events.order == ["ocr"]
        assert rep.record_check == rs.NEEDS_CONFIRMATION
        assert rep.file_url  # the file is still stored

    def test_failed_ocr_holds_the_upload(self, upload):
        rep = upload.run("Other", None, ocr_error=RuntimeError("tesseract crashed"))
        assert "chain" not in upload.events.order
        assert rep.record_check == rs.NEEDS_CONFIRMATION

    def test_prescription_waits_for_the_reading(self, upload):
        rep = upload.run("Prescription", None)
        assert rep.record_check == rs.CHECKING
        assert upload.events.queued == [rep.id]
        assert upload.events.order == []

    def test_with_the_check_off_everything_is_recorded_at_once(self, upload, monkeypatch):
        monkeypatch.setattr(settings, "RECORD_CHECK_ENABLED", False)
        rep = upload.run("MRI Scan", ocr(""))
        assert upload.events.order == ["chain", "ocr"]
        assert rep.record_check is None

    def test_ocr_still_gets_the_original_bytes(self, upload, monkeypatch):
        seen = []
        monkeypatch.setattr(report_service, "run_ocr", lambda r, data, db: seen.append(data) or ocr(XRAY_TEXT))
        file = SimpleNamespace(file=__import__("io").BytesIO(PDF), filename="r.pdf", content_type="application/pdf")
        report_service.upload_report(file, "Other", SimpleNamespace(id=uuid.uuid4()), _db(SimpleNamespace(id=uuid.uuid4())))
        assert seen == [PDF]


class TestPrescriptionSettles:
    @pytest.fixture(autouse=True)
    def chain(self, monkeypatch):
        self.sent = []
        monkeypatch.setattr(record_check, "blockchain_log", lambda *a, **k: self.sent.append(a[2]))

    def test_medicines_found_records_it(self):
        rep = report("Prescription", record=rs.CHECKING)
        record_check.settle_prescription(rep, SimpleNamespace(status="unverified", items=[{"name": "x"}]), MagicMock())
        assert rep.record_check == rs.PASSED and self.sent == ["upload"]

    def test_nothing_found_holds_it(self):
        rep = report("Prescription", record=rs.CHECKING)
        record_check.settle_prescription(rep, SimpleNamespace(status="unverified", items=[]), MagicMock())
        assert rep.record_check == rs.NEEDS_CONFIRMATION and self.sent == []

    def test_a_failed_reading_holds_it(self):
        rep = report("Prescription", record=rs.CHECKING)
        record_check.settle_prescription(rep, SimpleNamespace(status="failed", items=None), MagicMock())
        assert rep.record_check == rs.NEEDS_CONFIRMATION

    def test_a_held_prescription_is_recorded_if_a_retry_finds_medicines(self):
        rep = report("Prescription", record=rs.NEEDS_CONFIRMATION)
        record_check.settle_prescription(rep, SimpleNamespace(status="unverified", items=[{"name": "x"}]), MagicMock())
        assert rep.record_check == rs.PASSED and self.sent == ["upload"]

    @pytest.mark.parametrize("state", [None, rs.PASSED, rs.PATIENT_CONFIRMED])
    def test_already_settled_or_unchecked_reports_are_left_alone(self, state):
        rep = report("Prescription", record=state)
        record_check.settle_prescription(rep, SimpleNamespace(status="unverified", items=[{"name": "x"}]), MagicMock())
        assert rep.record_check == state and self.sent == []


# ── Patient confirms; delete; integrity wording ───────────────────────────────

def _routes(monkeypatch, record):
    sent, audit = [], []
    rep = SimpleNamespace(
        id=uuid.uuid4(), patient_id=uuid.uuid4(), record_check=record, upload_source="patient",
        original_filename="r.pdf", file_url="p/r.enc", file_hash_sha256="ab" * 32, medical_center=None,
    )
    patients = MagicMock()
    patients.filter.return_value.first.return_value = SimpleNamespace(id=rep.patient_id)
    found = MagicMock()
    found.filter.return_value.first.return_value = rep
    db = MagicMock()
    db.query.side_effect = lambda model: patients if model is Patient else found
    monkeypatch.setattr(record_check, "blockchain_log", lambda *a, **k: sent.append(a[2]))
    monkeypatch.setattr(reports_router, "blockchain_log", lambda *a, **k: sent.append("route-" + a[2]))
    monkeypatch.setattr(reports_router, "log_action", lambda *a, **k: audit.append(k["action"]))
    monkeypatch.setattr(reports_router, "delete_file", lambda path: None)
    monkeypatch.setattr(reports_router.imaging_service, "is_imaging", lambda r: False)
    return rep, db, SimpleNamespace(id=uuid.uuid4(), full_name="Ali"), sent, audit


class TestConfirm:
    def test_confirming_records_it_on_the_chain(self, monkeypatch):
        rep, db, user, sent, audit = _routes(monkeypatch, rs.NEEDS_CONFIRMATION)
        result = reports_router.confirm_record(str(rep.id), request=None, current_user=user, db=db)
        assert result == {"record_check": rs.PATIENT_CONFIRMED}
        assert rep.record_check == rs.PATIENT_CONFIRMED
        assert sent == ["upload"] and audit == ["record_confirmed"]

    @pytest.mark.parametrize("state", [None, rs.PASSED, rs.PATIENT_CONFIRMED])
    def test_nothing_to_confirm(self, monkeypatch, state):
        rep, db, user, sent, audit = _routes(monkeypatch, state)
        with pytest.raises(HTTPException) as exc:
            reports_router.confirm_record(str(rep.id), request=None, current_user=user, db=db)
        assert exc.value.status_code == 400
        assert sent == []

    def test_a_prescription_still_being_read_cannot_be_confirmed(self, monkeypatch):
        rep, db, user, sent, audit = _routes(monkeypatch, rs.CHECKING)
        with pytest.raises(HTTPException) as exc:
            reports_router.confirm_record(str(rep.id), request=None, current_user=user, db=db)
        assert exc.value.status_code == 409 and sent == []


class TestDeleteHeld:
    def test_deleting_a_held_record_writes_no_delete_event(self, monkeypatch):
        rep, db, user, sent, audit = _routes(monkeypatch, rs.NEEDS_CONFIRMATION)
        reports_router.delete_report(str(rep.id), request=None, current_user=user, db=db)
        assert sent == [] and audit == ["report_deleted"]
        db.delete.assert_called_once_with(rep)

    @pytest.mark.parametrize("state", [None, rs.PASSED, rs.PATIENT_CONFIRMED])
    def test_deleting_a_recorded_one_still_does(self, monkeypatch, state):
        rep, db, user, sent, audit = _routes(monkeypatch, state)
        reports_router.delete_report(str(rep.id), request=None, current_user=user, db=db)
        assert sent == ["route-delete"]


class TestIntegrityWording:
    def _verify(self, monkeypatch, record):
        monkeypatch.setattr(blockchain_service, "_is_configured", lambda: True)
        monkeypatch.setattr(blockchain_service, "_check_stored_file", lambda r: {"check": "stored_file", "passed": True})
        db = MagicMock()
        db.query.return_value.filter.return_value.order_by.return_value.first.return_value = None
        rep = SimpleNamespace(id=uuid.uuid4(), file_hash_sha256="ab" * 32, report_type="Other", record_check=record)
        return blockchain_service.verify_report_integrity(rep, db)

    def test_held_report_says_why(self, monkeypatch):
        result = self._verify(monkeypatch, rs.NEEDS_CONFIRMATION)
        assert result["status"] == "unverifiable"
        assert "not been confirmed as a medical record" in result["reason"]

    def test_normal_report_keeps_the_old_wording(self, monkeypatch):
        assert "no confirmed blockchain record yet" in self._verify(monkeypatch, None)["reason"]
