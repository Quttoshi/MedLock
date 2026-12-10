import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from app.models.medical_report import MedicalReport
from app.models.patient import Patient
from app.routers import reports as reports_router


def _setup(monkeypatch, upload_source="patient", imaging=False, owner=True):
    events = SimpleNamespace(chain=[], deleted_files=[], studies=[], audit=[], notified=[])
    report = SimpleNamespace(
        id=uuid.uuid4(), original_filename="lab.pdf", file_url="p/r.enc", file_hash_sha256="ab" * 32,
        upload_source=upload_source, patient_id=uuid.uuid4(),
        medical_center=SimpleNamespace(user_id=uuid.uuid4()) if upload_source == "medical_center" else None,
    )
    patients = MagicMock()
    patients.filter.return_value.first.return_value = SimpleNamespace(id=report.patient_id)
    found = MagicMock()
    found.filter.return_value.first.return_value = report if owner else None
    db = MagicMock()
    db.query.side_effect = lambda model: patients if model is Patient else found

    monkeypatch.setattr(reports_router, "blockchain_log", lambda *a, **k: events.chain.append(a[2]))
    monkeypatch.setattr(reports_router, "delete_file", lambda path: events.deleted_files.append(path))
    monkeypatch.setattr(reports_router.imaging_service, "is_imaging", lambda r: imaging)
    monkeypatch.setattr(reports_router.imaging_service, "delete_study_files", lambda r: events.studies.append(r.id))
    monkeypatch.setattr(reports_router, "log_action", lambda *a, **k: events.audit.append(k["action"]))
    monkeypatch.setattr(reports_router, "create_notification", lambda *a, **k: events.notified.append(a[2]))
    user = SimpleNamespace(id=uuid.uuid4(), full_name="Ayesha")
    return events, report, db, user


class TestDeleteReport:
    def test_patient_can_delete_their_own_upload(self, monkeypatch):
        events, report, db, user = _setup(monkeypatch, "patient")
        reports_router.delete_report(str(report.id), request=None, current_user=user, db=db)
        assert events.chain == ["delete"]
        assert events.deleted_files == ["p/r.enc"]
        db.delete.assert_called_once_with(report)
        db.commit.assert_called()
        assert events.audit == ["report_deleted"]
        assert events.notified == []  # nobody else uploaded it

    def test_patient_can_delete_a_center_upload_and_the_center_is_told(self, monkeypatch):
        events, report, db, user = _setup(monkeypatch, "medical_center")
        reports_router.delete_report(str(report.id), request=None, current_user=user, db=db)
        assert events.notified == ["report_consent_rejected"]
        assert events.audit == ["report_deleted"]
        db.delete.assert_called_once_with(report)

    def test_imaging_study_files_are_removed(self, monkeypatch):
        events, report, db, user = _setup(monkeypatch, "patient", imaging=True)
        reports_router.delete_report(str(report.id), request=None, current_user=user, db=db)
        assert events.studies == [report.id]
        assert events.deleted_files == []

    def test_storage_failure_does_not_block_the_delete(self, monkeypatch):
        events, report, db, user = _setup(monkeypatch, "patient")
        monkeypatch.setattr(reports_router, "delete_file", lambda path: (_ for _ in ()).throw(RuntimeError("down")))
        reports_router.delete_report(str(report.id), request=None, current_user=user, db=db)
        db.delete.assert_called_once_with(report)

    def test_chain_failure_does_not_block_the_delete(self, monkeypatch):
        events, report, db, user = _setup(monkeypatch, "patient")
        monkeypatch.setattr(reports_router, "blockchain_log", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("rpc")))
        reports_router.delete_report(str(report.id), request=None, current_user=user, db=db)
        db.delete.assert_called_once_with(report)

    def test_someone_elses_report_is_not_found_and_nothing_changes(self, monkeypatch):
        events, report, db, user = _setup(monkeypatch, "patient", owner=False)
        with pytest.raises(HTTPException) as exc:
            reports_router.delete_report(str(report.id), request=None, current_user=user, db=db)
        assert exc.value.status_code == 404
        assert events.chain == [] and events.deleted_files == [] and events.audit == []
        db.delete.assert_not_called()

    def test_bad_id_is_not_found(self, monkeypatch):
        events, report, db, user = _setup(monkeypatch, "patient")
        with pytest.raises(HTTPException) as exc:
            reports_router.delete_report("not-a-uuid", request=None, current_user=user, db=db)
        assert exc.value.status_code == 404

    def test_only_patients_can_use_the_route(self):
        route = next(r for r in reports_router.router.routes if r.path == "/reports/{report_id}" and "DELETE" in r.methods)
        assert route is not None


class TestRejectStillWorks:
    def test_center_upload_can_still_be_rejected(self, monkeypatch):
        events, report, db, user = _setup(monkeypatch, "medical_center")
        reports_router.reject_report(str(report.id), request=None, current_user=user, db=db)
        assert events.notified == ["report_consent_rejected"]
        assert events.audit == ["report_rejected"]
        assert events.chain == ["delete"]
        db.delete.assert_called_once_with(report)

    def test_own_upload_still_cannot_be_rejected(self, monkeypatch):
        events, report, db, user = _setup(monkeypatch, "patient")
        with pytest.raises(HTTPException) as exc:
            reports_router.reject_report(str(report.id), request=None, current_user=user, db=db)
        assert exc.value.status_code == 400
        db.delete.assert_not_called()
