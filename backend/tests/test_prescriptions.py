import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from app.services import prescription_service as rx

BACKEND = Path(__file__).resolve().parents[1]
EXPERIMENTS = BACKEND.parent / "experiments" / "rx_ocr"

MODEL_OUTPUT = {
    "items": [
        {"medicine": {"text": "augmentn", "name": "augmentn", "strength": "625mg", "match": "Augmentin",
                      "match_name": "augmentin", "match_score": 94.1, "box": [10, 20, 200, 60], "det_conf": 0.9,
                      "read_conf": 0.8},
         "doses": [{"lang": "ur", "box": [10, 70, 200, 100], "meanings": ["morning", "night"]},
                   {"lang": "en", "text": "1+1", "box": [210, 20, 260, 60], "meanings": ["morning", "night", "count"]}],
         "schedule": ["morning", "night", "count"], "confidence": 0.8, "needs_review": False, "reasons": []},
        {"medicine": {"text": "xyzol", "name": "xyzol", "strength": "", "match": None, "match_name": None,
                      "match_score": 40.0, "box": [10, 120, 150, 160], "det_conf": 0.6, "read_conf": 0.4},
         "doses": [], "schedule": [], "confidence": 0.0, "needs_review": True,
         "reasons": ["not in drug list", "no dose found"]},
    ],
    "unlinked_doses": [], "page_size": [800, 600], "models": {"reader": "reader"},
}


def reading(status="unverified"):
    return SimpleNamespace(status=status, items=rx.items_from_output(MODEL_OUTPUT), model_output=MODEL_OUTPUT,
                           edited_by_user_id=None, edited_at=None, verified_by_user_id=None, verified_at=None)


def user(role="patient"):
    return SimpleNamespace(id="u-1", role=role, full_name="Test")


def test_prescription_type_is_case_insensitive():
    assert rx.is_prescription("Prescription")
    assert rx.is_prescription(" prescription ")
    assert not rx.is_prescription("Lab Report")
    assert not rx.is_prescription(None)


def test_items_start_from_the_models_suggestion():
    items = rx.items_from_output(MODEL_OUTPUT)
    assert items[0]["name"] == "Augmentin"          # the drug-list match, not the raw reading
    assert items[0]["read_text"] == "augmentn"
    assert items[0]["schedule"] == ["morning", "night", "count"]
    assert items[0]["dose_text"] == "1+1" and items[0]["urdu_dose"]
    assert items[1]["name"] == "xyzol" and items[1]["needs_review"]


def test_patient_correction_keeps_model_fields_and_stays_unverified():
    r = reading()
    items = [dict(r.items[0], name="Augmentin 625", schedule=["night", "morning"]),
             {"id": r.items[1]["id"], "removed": True}]
    rx.apply_corrections(r, items, user(), MagicMock())
    assert r.status == "unverified"
    assert r.items[0]["name"] == "Augmentin 625"
    assert r.items[0]["schedule"] == ["morning", "night"]     # put back in the standard order
    assert r.items[0]["box"] == [10, 20, 200, 60]             # model fields kept
    assert r.items[1]["removed"] and r.items[1]["read_text"] == "xyzol"


def test_correction_after_verification_needs_a_doctor_again():
    r = reading("verified")
    r.verified_by_user_id, r.verified_at = "d-1", "yesterday"
    rx.apply_corrections(r, [dict(r.items[0], note="with food")], user(), MagicMock())
    assert r.status == "unverified" and r.verified_by_user_id is None and r.verified_at is None


def test_added_medicine_gets_its_own_id():
    r = reading()
    rx.apply_corrections(r, r.items + [{"name": "Panadol", "schedule": ["as_needed"]}], user(), MagicMock())
    added = r.items[-1]
    assert added["source"] == "added" and added["id"].startswith("u") and added["box"] is None


@pytest.mark.parametrize("items", [
    [{"id": "m1", "name": ""}],                     # a kept medicine needs a name
    [{"id": "m1", "schedule": ["sometimes"]}],     # unknown meaning
    [{"id": "m1", "name": 5}],                      # wrong type
    "not a list",
])
def test_bad_corrections_are_rejected(items):
    with pytest.raises(HTTPException):
        rx.apply_corrections(reading(), items, user(), MagicMock())


def test_text_is_trimmed_to_limits():
    r = reading()
    rx.apply_corrections(r, [dict(r.items[0], note="x" * 1000)], user(), MagicMock())
    assert len(r.items[0]["note"]) == rx.TEXT_LIMITS["note"]


def test_cannot_correct_before_reading_finished():
    with pytest.raises(HTTPException) as exc:
        rx.apply_corrections(reading("processing"), [], user(), MagicMock())
    assert exc.value.status_code == 409


def test_doctor_verifies_unverified_reading():
    r = reading()
    rx.verify(r, user("doctor"), MagicMock())
    assert r.status == "verified" and r.verified_by_user_id == "u-1" and r.verified_at


def test_cannot_verify_twice_or_empty():
    with pytest.raises(HTTPException):
        rx.verify(reading("verified"), user("doctor"), MagicMock())
    r = reading()
    for it in r.items:
        it["removed"] = True
    with pytest.raises(HTTPException):
        rx.verify(r, user("doctor"), MagicMock())


@pytest.mark.parametrize("size, codes", [
    ((600, 400), ["very_low_resolution"]),
    ((1000, 700), ["low_resolution"]),
    ((1600, 1200), []),
])
def test_resolution_warnings(size, codes):
    assert [w["code"] for w in rx.quality_warnings(size, MODEL_OUTPUT)] == codes


def test_warns_when_no_medicines_found():
    assert [w["code"] for w in rx.quality_warnings((2000, 1500), {"items": []})] == ["no_medicines"]


def test_missing_models_fail_cleanly(tmp_path, monkeypatch):
    monkeypatch.setattr(rx, "_pipeline", None)
    monkeypatch.setattr(rx, "_pipeline_error", None)
    monkeypatch.setattr(rx.settings, "RX_MODELS_DIR", str(tmp_path))
    status = rx.model_status()
    assert not status["available"] and "not installed" in status["error"]


def test_app_registers_prescription_routes():
    from app.main import app
    paths = {route.path for route in app.routes}
    assert {"/prescriptions/accuracy", "/prescriptions/my/{report_id}",
            "/prescriptions/patients/{patient_id}/{report_id}/verify"} <= paths


def test_accuracy_summary_is_complete():
    data = json.loads((BACKEND / "app" / "services" / "rx_ocr" / "accuracy.json").read_text(encoding="utf-8"))
    assert data["test_set"]["pages"] > 0 and data["readers"] and data["pipeline"]["medicine_names_correct"]


def test_verified_names_skip_removed_and_strengths():
    items = [{"name": "Frisium 10mg"}, {"name": "Tab. Epival"}, {"name": "Panadol", "removed": True},
             {"name": "7"}, {"name": "softin"}]
    assert list(rx.verified_names(items)) == [("frisium", "Frisium"), ("epival", "Epival"), ("softin", "softin")]


@pytest.mark.parametrize("text, kind", [
    ("7ml", "dose"), ("5 ml", "dose"), ("7ml + 7ml + 7ml", "dose"), ("½ tab", "dose"),
    ("250mg/5ml", "strength"), ("500mg", "strength"), ("120/80", "number"),
    ("1od", "dose"), ("1bd", "dose"), ("1hs-", "dose"), ("5days", "dose"),
])
def test_amounts_are_doses_not_strengths(text, kind):
    from app.services.rx_ocr.bhcp_common import english_kind
    assert english_kind(text) == kind


@pytest.fixture
def pipeline_module():
    pytest.importorskip("torch")
    pytest.importorskip("rapidfuzz")
    from app.services.rx_ocr import rx_pipeline
    return rx_pipeline


@pytest.fixture
def drug_list(pipeline_module, tmp_path):
    path = tmp_path / "drugs.csv"
    path.write_text("name,display,count,doctors,source\n"
                    "softin,Softin,7,2,bhcp\nepival,Epival,0,0,drap_names\nseptran ds,Septran DS,1,1,bhcp\n"
                    "septran,Septran,3,2,bhcp\natenolol,Atenolol,2,2,bhcp\n", encoding="utf-8")
    return pipeline_module.DrugList(path)


@pytest.mark.parametrize("name, short", [
    ("softin od od", "softin od"), ("ventexex", "ventex"), ("atenolol", "atenol"), ("panadol", "panadol"),
])
def test_drop_repeated_ending(pipeline_module, name, short):
    assert pipeline_module.drop_repeated_ending(name) == short


def test_best_match_fixes_repeats_and_suffixes(drug_list):
    assert drug_list.best_match("atenolol")[:2] == ("atenolol", 100.0)   # a real name is never shortened
    match, score, name = drug_list.best_match("softin od od")
    assert (match, score, name) == ("softin od", 100.0, "softin od")
    assert drug_list.display["softin od"] == "Softin OD"
    assert drug_list.best_match("septran ds")[:2] == ("septran ds", 100.0)   # an exact entry wins


def test_drug_list_learns_verified_names(drug_list):
    assert drug_list.match("frisium")[1] < 90
    pipeline = SimpleNamespace(drugs=drug_list)
    assert rx.learn_names([{"name": "Frisium 10mg"}, {"name": "Softin"}], pipeline) == 1   # Softin was listed
    assert drug_list.match("frisium") == ("frisium", 100.0)
    assert drug_list.display["frisium"] == "Frisium"


@pytest.mark.parametrize("text, why", [
    ("7ml", "amount"), ("5", "amount"), ("7m", "amount"), ("seizx", "word"), ("Seizure frequency", "word"),
    ("Softin", None), ("Panadol for fever", None), ("Ca-C 1000", None), ("Xyzolex", None),
])
def test_not_a_medicine(pipeline_module, drug_list, text, why):
    assert pipeline_module.not_a_medicine(text, drug_list) == why


def test_text_boxes_become_doses_only_when_switched_on_and_sure(pipeline_module, drug_list):
    from PIL import Image
    readings = {0: ("1+0+1", 0.9), 1: ("bd", 0.3), 2: ("hypertension", 0.9)}

    def fake_reader(crops):
        return [readings[i] for i in range(len(crops))]

    rx_ = pipeline_module.RxPipeline(None, fake_reader, None, drug_list)
    page = Image.new("RGB", (400, 300), "white")
    boxes = lambda: [pipeline_module.Box("text", (10, 10 + 40 * i, 100, 40 + 40 * i)) for i in range(3)]

    off = rx_.read_boxes(page, boxes())
    assert [b.cls for b in off] == ["text", "text", "text"]          # off by default: not read

    rx_.text_box_min_conf = 0.5
    on = rx_.read_boxes(page, boxes())
    assert [b.cls for b in on] == ["dosage_en", "text", "text"]       # "bd" read too unsurely
    assert on[0].meanings == ["morning", "night", "count"] and on[2].text is None


def test_english_volume_doses_mean_three_times(pipeline_module):
    assert pipeline_module.english_dose_meanings("7ml + 7ml + 7ml") == ["morning", "noon", "night", "count"]
    assert pipeline_module.english_dose_meanings("1+0+1") == ["morning", "night", "count"]


@pytest.mark.parametrize("read, repaired", [
    ("11111", "1+1+1"), ("1 1 1 1 1", "1+1+1"), ("111", "1+1"), ("1l1", "1+1"),
    ("1111", "1111"), ("1+0+1", "1+0+1"), ("1", "1"), ("500mg", "500mg"), ("", ""),
])
def test_plus_signs_read_as_ones_are_repaired(pipeline_module, read, repaired):
    assert pipeline_module.repair_plus_signs(read) == repaired


def test_plus_repair_applies_to_doses_not_names(pipeline_module, drug_list):
    from PIL import Image
    rx_ = pipeline_module.RxPipeline(None, lambda crops: [("11111", 0.9)] * len(crops), None, drug_list)
    boxes = [pipeline_module.Box("dosage_en", (10, 10, 100, 40)), pipeline_module.Box("medicine", (10, 50, 100, 80))]
    rx_.read_boxes(Image.new("RGB", (200, 100), "white"), boxes)
    assert boxes[0].text == "1+1+1" and boxes[0].raw_text == "11111"
    assert boxes[0].meanings == ["morning", "noon", "night", "count"]
    assert boxes[1].raw_text == "11111"          # a name is never turned into a dose


@pytest.mark.parametrize("text, meanings", [
    ("1bd", ["morning", "night", "count"]), ("1od", ["daily", "count"]), ("1hs", ["night", "count"]),
    ("1 bd", ["morning", "night", "count"]), ("1x1", ["morning", "night", "daily", "count"]),
])
def test_codes_glued_to_a_number_are_understood(pipeline_module, text, meanings):
    assert pipeline_module.english_dose_meanings(text) == meanings


@pytest.mark.skipif(not EXPERIMENTS.exists(), reason="experiments folder not present")
@pytest.mark.parametrize("name", ["rx_pipeline.py", "bhcp_common.py"])
def test_backend_copy_matches_experiments(name):
    digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    assert digest(BACKEND / "app" / "services" / "rx_ocr" / name) == digest(EXPERIMENTS / name), (
        f"Copy experiments/rx_ocr/{name} to backend/app/services/rx_ocr/ after changing it")
