// Whether an upload was recorded on the blockchain, and why not. Mirrors services/record_status.py.
// A missing value means the report was never checked (older reports, scans, medical-center uploads)
// and counts as recorded.

export const NEEDS_CONFIRMATION = "needs_confirmation";
export const CHECKING = "checking";
export const PATIENT_CONFIRMED = "patient_confirmed";

// Not on the blockchain (yet).
export function isHeld(recordCheck) {
  return recordCheck === NEEDS_CONFIRMATION || recordCheck === CHECKING;
}

// What a doctor should know about where the record came from, or "" when there is nothing to say.
export function doctorNote(recordCheck) {
  if (recordCheck === PATIENT_CONFIRMED) return "Confirmed as a medical record by the patient";
  if (isHeld(recordCheck)) return "Not confirmed as a medical record";
  return "";
}
