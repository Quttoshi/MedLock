"""The values of MedicalReport.record_check: whether a report is on the blockchain, and why not.

NULL means the report was never checked (older reports, imaging studies and medical-center uploads)
and counts as recorded.
"""
PASSED = "passed"                     # looked like a medical record; recorded on the blockchain
CHECKING = "checking"                 # a prescription still being read; recorded once it has been
NEEDS_CONFIRMATION = "needs_confirmation"  # could not tell; stored privately, not recorded until the patient confirms
PATIENT_CONFIRMED = "patient_confirmed"    # the patient said it is a medical record; recorded

# Reports that have no blockchain entry (yet).
HELD = (CHECKING, NEEDS_CONFIRMATION)


def is_held(report) -> bool:
    return getattr(report, "record_check", None) in HELD
