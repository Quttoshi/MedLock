import io
import uuid
import zipfile
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pydicom
import pytest
from fastapi import HTTPException
from PIL import Image
from pydicom.data import get_testdata_file

from app.config import settings
from app.models.medical_report import MedicalReport
from app.models.patient import Patient
from app.routers import imaging as imaging_router
from app.services import record_check, report_service, upload_guard

PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF"
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _image(fmt: str, size=(40, 30)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, (200, 30, 30)).save(buffer, format=fmt)
    return buffer.getvalue()


def _docx() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<document/>")
    return buffer.getvalue()


def _upload(data: bytes, filename: str, content_type: str):
    return SimpleNamespace(file=io.BytesIO(data), filename=filename, content_type=content_type)


def _detail(exc) -> str:
    return exc.value.detail


class TestFileType:
    @pytest.mark.parametrize("data, content_type, filename", [
        (PDF, "application/pdf", "lab.pdf"),
        (_image("JPEG"), "image/jpeg", "scan.jpg"),
        (_image("PNG"), "image/png", "scan.png"),
        (_image("TIFF"), "image/tiff", "scan.tiff"),
        (_docx(), DOCX_TYPE, "note.docx"),
        (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64, "application/msword", "note.doc"),
    ])
    def test_real_files_pass(self, data, content_type, filename):
        assert upload_guard.verify_file_type(data, content_type, filename)

    def test_pdf_marker_may_follow_a_little_junk(self):
        assert upload_guard.verify_file_type(b"\n\n  junk" + PDF, "application/pdf", "lab.pdf") == "pdf"

    def test_pdf_marker_far_into_the_file_is_not_enough(self):
        with pytest.raises(HTTPException):
            upload_guard.verify_file_type(b"x" * 2000 + PDF, "application/pdf", "lab.pdf")

    def test_fake_pdf_is_rejected_with_a_clear_message(self):
        with pytest.raises(HTTPException) as exc:
            upload_guard.verify_file_type(b"MZ\x90\x00 this is a program", "application/pdf", "lab_report.pdf")
        assert exc.value.status_code == 400
        assert "does not look like a real PDF" in _detail(exc)

    def test_text_renamed_to_png_is_rejected(self):
        with pytest.raises(HTTPException):
            upload_guard.verify_file_type(b"hello world", "image/png", "photo.png")

    def test_png_sent_as_pdf_is_rejected(self):
        with pytest.raises(HTTPException):
            upload_guard.verify_file_type(_image("PNG"), "application/pdf", "scan.pdf")

    def test_wrong_extension_is_rejected(self):
        # A real PDF whose name says .png, even though the declared type is right.
        with pytest.raises(HTTPException) as exc:
            upload_guard.verify_file_type(PDF, "application/pdf", "lab.png")
        assert ".png" in _detail(exc)

    def test_unknown_extension_is_not_judged(self):
        assert upload_guard.verify_file_type(PDF, "application/pdf", "lab_report") == "pdf"

    def test_jpg_and_jpeg_and_doc_docx_extensions_are_interchangeable(self):
        assert upload_guard.verify_file_type(_image("JPEG"), "image/jpeg", "a.JPEG") == "jpeg"
        assert upload_guard.verify_file_type(_docx(), "application/msword", "a.doc") == "word"

    def test_zip_without_word_files_is_not_a_docx(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("notes.txt", "hello")
        with pytest.raises(HTTPException):
            upload_guard.verify_file_type(buffer.getvalue(), DOCX_TYPE, "note.docx")

    def test_dicom_is_not_a_report_type(self):
        # DICOM never goes through this check; it uses its own endpoints and checks.
        # (Some DICOM files even carry a TIFF header in their preamble, which is allowed by the standard.)
        dataset = pydicom.dcmread(get_testdata_file("CT_small.dcm"))
        dataset.preamble = b"\x00" * 128
        buffer = io.BytesIO()
        dataset.save_as(buffer)
        assert buffer.getvalue()[128:132] == b"DICM"
        assert upload_guard.detect_kind(buffer.getvalue()) is None


class TestSizeCap:
    def test_file_at_the_limit_is_read(self):
        data = b"a" * 3000
        assert upload_guard.read_limited(_upload(data, "a.pdf", "application/pdf"), 3000) == data

    def test_file_over_the_limit_is_rejected(self):
        with pytest.raises(HTTPException) as exc:
            upload_guard.read_limited(_upload(b"a" * 3001, "a.pdf", "application/pdf"), 3000)
        assert exc.value.status_code == 400
        assert "must not exceed" in _detail(exc)

    def test_reading_stops_early_instead_of_loading_everything(self, monkeypatch):
        monkeypatch.setattr(upload_guard, "CHUNK_SIZE", 1000)
        stream = io.BytesIO(b"a" * 100_000)
        with pytest.raises(HTTPException):
            upload_guard.read_limited(SimpleNamespace(file=stream), 2500)
        assert stream.tell() <= 3000

    def test_standard_limit_is_ten_megabytes(self):
        assert report_service.MAX_FILE_SIZE == 10 * 1024 * 1024


class TestImageSize:
    def test_normal_image_passes(self):
        upload_guard.check_image_size(_image("PNG", (800, 600)), "png")

    def test_image_over_the_pixel_cap_is_rejected(self, monkeypatch):
        monkeypatch.setattr(settings, "UPLOAD_MAX_MEGAPIXELS", 1)
        with pytest.raises(HTTPException) as exc:
            upload_guard.check_image_size(_image("PNG", (1500, 1000)), "png")
        assert "too large" in _detail(exc)

    def test_image_bomb_is_rejected_without_decoding_it(self):
        # 121 megapixels as a 1-bit PNG: small on disk, huge once unpacked.
        buffer = io.BytesIO()
        Image.new("1", (11000, 11000), 0).save(buffer, format="PNG")
        assert len(buffer.getvalue()) < 10 * 1024 * 1024
        with pytest.raises(HTTPException):
            upload_guard.check_image_size(buffer.getvalue(), "png")

    def test_pdf_has_no_pixel_cap(self):
        upload_guard.check_image_size(PDF, "pdf")

    def test_unreadable_header_is_left_for_later_steps(self):
        upload_guard.check_image_size(b"\xff\xd8\xff garbage", "jpeg")


def _db(count: int, patient=None):
    """A fake session: Patient lookups find `patient`, report lookups find no duplicate and count `count`."""
    reports = MagicMock()
    reports.filter.return_value.first.return_value = None
    reports.filter.return_value.filter.return_value.count.return_value = count
    patients = MagicMock()
    patients.filter.return_value.first.return_value = patient
    db = MagicMock()
    db.query.side_effect = lambda model: patients if model is Patient else reports
    return db


class TestDailyLimit:
    def test_patient_default_is_30_and_center_default_is_200(self):
        assert settings.DAILY_UPLOAD_LIMIT_PATIENT == 30
        assert settings.DAILY_UPLOAD_LIMIT_CENTER == 200

    def test_patient_can_upload_up_to_the_limit(self):
        upload_guard.check_daily_limit(_db(29), patient_id=uuid.uuid4())

    def test_31st_patient_upload_is_refused(self):
        with pytest.raises(HTTPException) as exc:
            upload_guard.check_daily_limit(_db(30), patient_id=uuid.uuid4())
        assert exc.value.status_code == 429
        assert "Daily upload limit reached (30" in _detail(exc)

    def test_center_can_upload_up_to_the_limit(self):
        upload_guard.check_daily_limit(_db(199), medical_center_id=uuid.uuid4())

    def test_201st_center_upload_is_refused(self):
        with pytest.raises(HTTPException) as exc:
            upload_guard.check_daily_limit(_db(200), medical_center_id=uuid.uuid4())
        assert exc.value.status_code == 429
        assert "200" in _detail(exc)

    def test_limits_come_from_settings(self, monkeypatch):
        monkeypatch.setattr(settings, "DAILY_UPLOAD_LIMIT_PATIENT", 2)
        with pytest.raises(HTTPException):
            upload_guard.check_daily_limit(_db(2), patient_id=uuid.uuid4())

    def test_needs_exactly_one_owner(self):
        with pytest.raises(ValueError):
            upload_guard.check_daily_limit(_db(0))

    def test_only_the_last_24_hours_are_counted(self):
        db = _db(0)
        upload_guard.check_daily_limit(db, patient_id=uuid.uuid4())
        cutoff = db.query.side_effect(MedicalReport).filter.call_args.args[0].right.value
        age = datetime.utcnow() - cutoff
        assert timedelta(hours=23, minutes=59) < age < timedelta(hours=24, minutes=1)


# ── The patient upload, end to end with storage / chain / OCR faked ───────────

@pytest.fixture
def patient_upload(monkeypatch):
    calls = SimpleNamespace(stored=[], ocr=[], chain=[])
    monkeypatch.setattr(report_service, "upload_file", lambda data, path, content_type=None: calls.stored.append(path) or path)
    monkeypatch.setattr(record_check, "blockchain_log", lambda *a, **k: calls.chain.append(a))
    # These tests are about the upload checks; the record check has its own tests.
    monkeypatch.setattr(settings, "RECORD_CHECK_ENABLED", False)
    monkeypatch.setattr(report_service, "run_ocr", lambda report, data, db: calls.ocr.append(data))
    monkeypatch.setattr(report_service, "create_notification", lambda *a, **k: None)
    monkeypatch.setattr(report_service.prescriptions, "is_prescription", lambda t: False)
    patient = SimpleNamespace(id=uuid.uuid4())
    user = SimpleNamespace(id=uuid.uuid4())

    def run(data, filename, content_type, count=0):
        db = _db(count, patient)
        return report_service.upload_report(_upload(data, filename, content_type), "lab_report", user, db), db

    return SimpleNamespace(run=run, calls=calls)


class TestPatientUpload:
    @pytest.mark.parametrize("data, filename, content_type", [
        (PDF, "lab.pdf", "application/pdf"),
        (_image("JPEG"), "lab.jpg", "image/jpeg"),
        (_image("PNG"), "lab.png", "image/png"),
        (_image("TIFF"), "lab.tiff", "image/tiff"),
        (_docx(), "note.docx", DOCX_TYPE),
    ])
    def test_real_files_are_stored_and_read(self, patient_upload, data, filename, content_type):
        report, db = patient_upload.run(data, filename, content_type)
        assert report.original_filename == filename
        assert len(patient_upload.calls.stored) == 1
        assert patient_upload.calls.ocr == [data]  # OCR still gets the original bytes, unchanged
        assert len(patient_upload.calls.chain) == 1

    def test_fake_pdf_is_rejected_and_nothing_is_stored(self, patient_upload):
        with pytest.raises(HTTPException) as exc:
            patient_upload.run(b"not a pdf at all", "lab_report.pdf", "application/pdf")
        assert exc.value.status_code == 400
        assert patient_upload.calls.stored == []
        assert patient_upload.calls.chain == []
        assert patient_upload.calls.ocr == []

    def test_oversized_file_is_rejected(self, patient_upload, monkeypatch):
        monkeypatch.setattr(report_service, "MAX_FILE_SIZE", 100)
        with pytest.raises(HTTPException) as exc:
            patient_upload.run(PDF + b"a" * 200, "lab.pdf", "application/pdf")
        assert "must not exceed" in exc.value.detail
        assert patient_upload.calls.stored == []

    def test_image_bomb_is_rejected(self, patient_upload, monkeypatch):
        monkeypatch.setattr(settings, "UPLOAD_MAX_MEGAPIXELS", 1)
        with pytest.raises(HTTPException):
            patient_upload.run(_image("PNG", (1500, 1000)), "photo.png", "image/png")
        assert patient_upload.calls.stored == []

    def test_30th_upload_works_and_31st_is_refused(self, patient_upload):
        patient_upload.run(PDF, "a.pdf", "application/pdf", count=29)
        with pytest.raises(HTTPException) as exc:
            patient_upload.run(PDF, "b.pdf", "application/pdf", count=30)
        assert exc.value.status_code == 429
        assert len(patient_upload.calls.stored) == 1


# ── Imaging endpoints: only the daily limit is added ──────────────────────────

class TestImagingDailyLimit:
    def _patient_db(self, count):
        return _db(count, SimpleNamespace(id=uuid.uuid4()))

    def test_patient_imaging_upload_over_the_limit_is_refused_before_reading(self, monkeypatch):
        def fail(*a, **k):
            raise AssertionError("the file should not be read once the limit is reached")
        monkeypatch.setattr(imaging_router.imaging_service, "create_imaging_upload", fail)
        with pytest.raises(HTTPException) as exc:
            imaging_router.upload_imaging(
                background_tasks=MagicMock(), file=_upload(b"DICM", "ct.dcm", "application/dicom"),
                request=None, current_user=SimpleNamespace(id=uuid.uuid4()), db=self._patient_db(30),
            )
        assert exc.value.status_code == 429

    def test_patient_imaging_upload_under_the_limit_still_works(self, monkeypatch):
        study = SimpleNamespace(
            id=uuid.uuid4(), processing_status="queued", series_count=0, instance_count=0,
        )
        report = SimpleNamespace(
            id=uuid.uuid4(), original_filename="ct.dcm", report_type="imaging", upload_source="patient",
            imaging_study=study, uploaded_at=None,
        )
        monkeypatch.setattr(imaging_router.imaging_service, "create_imaging_upload", lambda *a, **k: report)
        monkeypatch.setattr(imaging_router, "log_action", lambda *a, **k: None)
        background = MagicMock()
        result = imaging_router.upload_imaging(
            background_tasks=background, file=_upload(b"DICM", "ct.dcm", "application/dicom"),
            request=None, current_user=SimpleNamespace(id=uuid.uuid4()), db=self._patient_db(29),
        )
        assert result["id"] == str(report.id)
        background.add_task.assert_called_once()

    def test_center_imaging_upload_over_the_limit_is_refused(self, monkeypatch):
        monkeypatch.setattr(imaging_router, "_get_mc", lambda user, db: SimpleNamespace(id=uuid.uuid4()))
        with pytest.raises(HTTPException) as exc:
            imaging_router.mc_upload_imaging(
                background_tasks=MagicMock(), file=_upload(b"DICM", "ct.dcm", "application/dicom"),
                patient_email="p@example.com", patient_cnic=None, patient_dob=None, request=None,
                current_user=SimpleNamespace(id=uuid.uuid4()), db=_db(200),
            )
        assert exc.value.status_code == 429
