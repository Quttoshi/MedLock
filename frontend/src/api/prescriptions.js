import api from "./axios";

const getHeaders = (token) => ({ Authorization: `Bearer ${token}` });

// Handwritten prescriptions read by MedLock's models. The patient can correct the
// medicines; a doctor with access corrects and verifies them.

// Patients upload "Prescription" and medical centres "prescription".
export const isPrescription = (reportType) => (reportType || "").trim().toLowerCase() === "prescription";

// How accurately the models read prescriptions from doctors they never saw (measured offline).
export const getRxAccuracy = (token) => api.get("/prescriptions/accuracy", { headers: getHeaders(token) });

// ── Patient ─────────────────────────────────────────────────────────────────────

export const getMyPrescription = (token, reportId) =>
  api.get(`/prescriptions/my/${reportId}`, { headers: getHeaders(token) });

// The page as the models saw it (JPEG); boxes in the reading refer to this image.
export const getMyPrescriptionPage = (token, reportId) =>
  api.get(`/prescriptions/my/${reportId}/page`, { headers: getHeaders(token), responseType: "blob" });

export const saveMyPrescription = (token, reportId, items) =>
  api.patch(`/prescriptions/my/${reportId}`, { items }, { headers: getHeaders(token) });

export const retryMyPrescription = (token, reportId) =>
  api.post(`/prescriptions/my/${reportId}/retry`, {}, { headers: getHeaders(token) });

// ── Doctor ──────────────────────────────────────────────────────────────────────

export const getPatientPrescription = (token, patientId, reportId) =>
  api.get(`/prescriptions/patients/${patientId}/${reportId}`, { headers: getHeaders(token) });

export const getPatientPrescriptionPage = (token, patientId, reportId) =>
  api.get(`/prescriptions/patients/${patientId}/${reportId}/page`, {
    headers: getHeaders(token),
    responseType: "blob",
  });

export const savePatientPrescription = (token, patientId, reportId, items) =>
  api.patch(`/prescriptions/patients/${patientId}/${reportId}`, { items }, { headers: getHeaders(token) });

export const verifyPatientPrescription = (token, patientId, reportId) =>
  api.post(`/prescriptions/patients/${patientId}/${reportId}/verify`, {}, { headers: getHeaders(token) });
