import { useState, useEffect, useCallback } from "react";
import { useParams, Link, useNavigate } from "react-router-dom";
import { Download, ShieldCheck, ExternalLink, Trash2, FileQuestion } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import api from "../../api/axios";
import IntegrityCheck from "../../components/IntegrityCheck";
import ImagingStudyView from "../../components/ImagingStudyView";
import ReportThreads from "../../components/ReportThreads";
import ReportResults from "../../components/results/ReportResults";
import { getMyReportResults } from "../../api/results";
import PrescriptionReading from "../../components/prescriptions/PrescriptionReading";
import {
  getMyPrescription,
  getMyPrescriptionPage,
  isPrescription,
  retryMyPrescription,
  saveMyPrescription,
} from "../../api/prescriptions";
import { imagingDownloadName } from "../../utils/imaging";
import StatusPill from "../../components/ui/StatusPill";
import { sourceLabel } from "../../adapters/patientStory";
import Breadcrumbs from "../../components/ui/Breadcrumbs";
import ConfirmDialog from "../../components/ui/ConfirmDialog";
import { parseServerDate } from "../../utils/dates";
import { CHECKING, NEEDS_CONFIRMATION, isHeld } from "../../utils/recordCheck";

function BlockchainBadge({ logs, held }) {
  if (held) return <StatusPill tone="plain">Not on the blockchain</StatusPill>;
  if (!logs || logs.length === 0) return null;

  const confirmed = logs.some((l) => l.status === "confirmed");
  const pending = logs.some((l) => l.status === "pending");

  if (confirmed) return <StatusPill tone="ok">Recorded on Sepolia testnet</StatusPill>;
  if (pending) return <StatusPill tone="warn">Recording on blockchain</StatusPill>;
  return <StatusPill tone="plain">Not on chain yet</StatusPill>;
}

function ReportDetail() {
  const { id } = useParams();
  const { token } = useAuth();
  const navigate = useNavigate();

  const [report, setReport] = useState(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [confirmError, setConfirmError] = useState("");
  const [blockchainLogs, setBlockchainLogs] = useState([]);
  const [loading, setLoading] = useState(true);

  // Stable references: ImagingStudyView reloads whenever these change.
  const fetchImagingStudy = useCallback(
    () => api.get(`/reports/${id}/imaging`, { headers: { Authorization: `Bearer ${token}` } }),
    [id, token]
  );
  const fetchImagingSlices = useCallback(
    (seriesId, onProgress) =>
      api.get(`/reports/${id}/imaging/series/${seriesId}/slices`, {
        headers: { Authorization: `Bearer ${token}` },
        responseType: "arraybuffer",
        onDownloadProgress: onProgress,
      }),
    [id, token]
  );
  const fetchImagingPreview = useCallback(
    (seriesId) =>
      api.get(`/reports/${id}/imaging/series/${seriesId}/preview`, {
        headers: { Authorization: `Bearer ${token}` },
        responseType: "blob",
      }),
    [id, token]
  );

  const fetchResults = useCallback(() => getMyReportResults(token, id), [id, token]);
  const fetchPrescription = useCallback(() => getMyPrescription(token, id), [id, token]);
  const fetchPrescriptionPage = useCallback(() => getMyPrescriptionPage(token, id), [id, token]);
  const savePrescription = useCallback((items) => saveMyPrescription(token, id, items), [id, token]);
  const retryPrescription = useCallback(() => retryMyPrescription(token, id), [id, token]);

  // ── Fetch Report + Blockchain ────────────────────────
  useEffect(() => {
    const headers = { Authorization: `Bearer ${token}` };
    const fetchAll = async () => {
      try {
        const res = await api.get(`/reports/${id}`, { headers });
        setReport(res.data);
        try {
          const chainRes = await api.get(`/reports/${id}/blockchain`, { headers });
          let logs = chainRes.data;
          // Auto-confirm any pending transactions
          if (logs.some((l) => l.status === "pending")) {
            try {
              await api.post(`/reports/${id}/blockchain/confirm`, {}, { headers });
              const refreshed = await api.get(`/reports/${id}/blockchain`, { headers });
              logs = refreshed.data;
            } catch {
              // Still pending; it shows as such until the next visit.
            }
          }
          setBlockchainLogs(logs);
        } catch {
          setBlockchainLogs([]);
        }
      } catch {
        setReport(null);
      } finally {
        setLoading(false);
      }
    };
    fetchAll();
  }, [id, token]);

  // A prescription is recorded once the models have read it, so refresh until that has happened.
  const checking = report?.record_check === CHECKING;
  useEffect(() => {
    if (!checking) return undefined;
    const headers = { Authorization: `Bearer ${token}` };
    const timer = setInterval(async () => {
      try {
        const res = await api.get(`/reports/${id}`, { headers });
        if (res.data.record_check !== CHECKING) {
          setReport(res.data);
          const chainRes = await api.get(`/reports/${id}/blockchain`, { headers });
          setBlockchainLogs(chainRes.data);
        }
      } catch {
        // Try again at the next tick.
      }
    }, 8000);
    return () => clearInterval(timer);
  }, [checking, id, token]);

  // ── Confirm that this is a medical record ────────────
  const handleConfirmRecord = async () => {
    setConfirming(true);
    setConfirmError("");
    const headers = { Authorization: `Bearer ${token}` };
    try {
      const res = await api.post(`/reports/${id}/confirm-record`, {}, { headers });
      setReport((r) => ({ ...r, record_check: res.data.record_check }));
      const chainRes = await api.get(`/reports/${id}/blockchain`, { headers });
      setBlockchainLogs(chainRes.data);
    } catch (err) {
      setConfirmError(err.response?.data?.detail || "Could not confirm this record. Please try again.");
    } finally {
      setConfirming(false);
    }
  };

  // ── Download Report ──────────────────────────────────
  const handleDownload = async () => {
    try {
      const res = await api.get(`/reports/${id}/download`, {
        headers: { Authorization: `Bearer ${token}` },
        responseType: "blob",
      });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement("a");
      link.href = url;
      link.setAttribute(
        "download",
        report.report_type === "imaging"
          ? imagingDownloadName(report.original_filename)
          : report.original_filename || "report"
      );
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch {
      alert("Download failed. Please try again.");
    }
  };

  // ── Delete Report ────────────────────────────────────
  const handleDelete = async () => {
    setDeleting(true);
    setDeleteError("");
    try {
      await api.delete(`/reports/${id}`, { headers: { Authorization: `Bearer ${token}` } });
      navigate("/patient/reports", { replace: true });
    } catch (err) {
      setDeleting(false);
      setConfirmDelete(false);
      setDeleteError(err.response?.data?.detail || "Could not delete this record. Please try again.");
    }
  };

  const formatDate = (dateStr) =>
    parseServerDate(dateStr).toLocaleDateString("en-PK", {
      day: "numeric", month: "long", year: "numeric",
      hour: "2-digit", minute: "2-digit",
    });

  // ── Not found ────────────────────────────────────────
  if (!loading && !report) {
    return (
      <div className="mx-auto max-w-4xl py-24 text-center">
        <p className="display text-xl text-ink">Report not found</p>
        <Link to="/patient/reports" className="link mt-4 inline-block text-sm">
          Back to your records
        </Link>
      </div>
    );
  }

  // ── Loading ───────────────────────────────────────────
  if (loading) {
    return <p className="py-24 text-center text-muted">Loading your record...</p>;
  }

  return (
    <div className="mx-auto max-w-4xl space-y-5">

      <Breadcrumbs items={[{ label: "Records", to: "/patient/reports" }, { label: "Report" }]} />

      {/* Header */}
      <section className="card card-pad">
        <div className="flex flex-wrap items-start justify-between gap-5">
          <div className="min-w-0">
            <p className="eyebrow">{report.report_type}</p>
            <h1 className="display mt-2 break-words text-[26px] leading-tight text-ink sm:text-[30px]">
              {report.original_filename || report.name}
            </h1>
            <p className="mt-2 text-sm text-muted">
              Uploaded {formatDate(report.uploaded_at || report.upload_date)}
            </p>
            <p className="text-sm text-muted">{sourceLabel(report.upload_source)}</p>
            {deleteError && (
              <p role="alert" className="mt-3 text-sm font-semibold text-bad-ink">{deleteError}</p>
            )}
          </div>
          <div className="flex flex-col items-start gap-3 sm:items-end">
            <BlockchainBadge logs={blockchainLogs} held={isHeld(report.record_check)} />
            <button type="button" onClick={handleDownload} className="btn btn-secondary btn-sm">
              <Download aria-hidden="true" size={16} />
              Download original
            </button>
            <button type="button" onClick={() => setConfirmDelete(true)} className="btn btn-sm border-bad bg-transparent text-bad-ink hover:bg-bad-subtle">
              <Trash2 aria-hidden="true" size={16} />
              Delete this record
            </button>
          </div>
        </div>
      </section>

      {report.record_check === NEEDS_CONFIRMATION && (
        <section className="card flex flex-wrap items-center gap-4 border-warn/40 bg-warn-subtle/40 p-5" aria-labelledby="record-heading">
          <FileQuestion aria-hidden="true" size={24} className="flex-shrink-0 text-warn-ink" />
          <div className="min-w-0 flex-1">
            <h2 id="record-heading" className="text-base font-bold text-ink">We could not tell this is a medical record</h2>
            <p className="mt-1 text-sm leading-6 text-ink-soft">
              It is stored privately and encrypted, but it is not recorded on the blockchain. If it is a real medical
              record, confirm it and it will be recorded. Otherwise you can delete it.
            </p>
            {confirmError && <p role="alert" className="mt-2 text-sm font-semibold text-bad-ink">{confirmError}</p>}
          </div>
          <button type="button" onClick={handleConfirmRecord} disabled={confirming} className="btn btn-primary btn-sm">
            {confirming ? "Please wait..." : "This is a medical record"}
          </button>
        </section>
      )}
      {report.record_check === CHECKING && (
        <section className="card flex items-center gap-4 p-5" aria-live="polite">
          <FileQuestion aria-hidden="true" size={24} className="flex-shrink-0 text-muted" />
          <p className="text-sm leading-6 text-ink-soft">
            We are reading this prescription. It is recorded on the blockchain once medicines have been found in it.
          </p>
        </section>
      )}

      {/* Imaging Study */}
      {report.report_type === "imaging" && (
        <section className="card card-pad">
          <h2 className="display mb-4 text-xl text-ink">Imaging study</h2>
          <ImagingStudyView
            fetchStudy={fetchImagingStudy}
            fetchPreview={fetchImagingPreview}
            fetchSlices={fetchImagingSlices}
          />
        </section>
      )}

      {/* A handwritten prescription: the medicines MedLock read. The patient can correct
          them; only a doctor can verify them. */}
      {isPrescription(report.report_type) && (
        <PrescriptionReading
          token={token}
          load={fetchPrescription}
          loadPage={fetchPrescriptionPage}
          save={savePrescription}
          retry={retryPrescription}
          canEdit
          role="patient"
        />
      )}

      {/* Values read from a lab report, with range bars; the patient can check them. */}
      {report.report_type !== "imaging" && !isPrescription(report.report_type) && (
        <ReportResults token={token} load={fetchResults} canConfirm />
      )}

      {/* Questions: private threads with the doctors who have access. Medical-center
          uploads can be discussed once the patient approves them. */}
      {report.is_approved !== false && <ReportThreads token={token} reportId={id} role="patient" />}

      {/* Integrity */}
      <section className="card card-pad">
        <h2 className="display flex items-center gap-2.5 text-xl text-ink">
          <ShieldCheck aria-hidden="true" size={24} className="text-brand" />
          File integrity
        </h2>
        <p className="mt-2 text-sm leading-6 text-muted">
          Your file is encrypted with AES 256 before storage. Its SHA 256 fingerprint is recorded on Ethereum Sepolia testnet, so any change to the file can be detected.
        </p>
        <div className="card-inset mt-4 p-4">
          <p className="eyebrow mb-1.5">SHA 256 fingerprint</p>
          <p className="hash !text-ink-soft">{report.file_hash_sha256}</p>
        </div>
        {blockchainLogs.length > 0 && (
          <ul className="mt-3 space-y-2">
            {blockchainLogs.map((log) => (
              <li key={log.id} className="card-inset flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-3 text-sm">
                <span className="font-semibold capitalize text-ink">{log.event_type?.replace("_", " ")}</span>
                <span className={`font-semibold capitalize ${log.status === "confirmed" ? "text-ok-ink" : "text-warn-ink"}`}>
                  {log.status}
                </span>
                {log.explorer_url && (
                  <a href={log.explorer_url} target="_blank" rel="noopener noreferrer" className="link inline-flex items-center gap-1">
                    View on Etherscan
                    <ExternalLink aria-hidden="true" size={14} />
                  </a>
                )}
              </li>
            ))}
          </ul>
        )}
        <IntegrityCheck
          verify={() =>
            api.get(`/reports/${id}/verify`, { headers: { Authorization: `Bearer ${token}` } })
          }
        />
      </section>

      <ConfirmDialog
        open={confirmDelete}
        title="Delete this record?"
        confirmLabel="Delete record"
        tone="danger"
        busy={deleting}
        onConfirm={handleDelete}
        onCancel={() => setConfirmDelete(false)}
      >
        The file, its extracted results and any messages about it will be removed from MedLock for good.
        Doctors who had access will no longer see it. A "deleted" entry stays on the blockchain, which cannot be
        erased.
      </ConfirmDialog>
    </div>
  );
}

export default ReportDetail;
