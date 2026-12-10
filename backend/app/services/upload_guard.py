"""Safety checks for report uploads: real file type, size cap, image size cap, daily limit.

DICOM studies are not handled here. They go through the imaging endpoints, which have their own
strict checks (`dicom_service.parse_upload`); only the daily limit is shared with them.
"""
import io
import os
import warnings
import zipfile
from datetime import datetime, timedelta
from typing import Optional

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.config import settings
from app.models.medical_report import MedicalReport

CHUNK_SIZE = 1024 * 1024
PDF_SCAN_BYTES = 1024  # "%PDF" may be preceded by a little junk, as the PDF spec allows
MAX_TIFF_FRAMES_CHECKED = 20

# Kinds are what the bytes look like; Word is one family because .doc and .docx are often mixed up.
_CONTENT_TYPE_KIND = {
    "application/pdf": "pdf",
    "image/jpeg": "jpeg",
    "image/png": "png",
    "image/tiff": "tiff",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "word",
    "application/msword": "word",
}
_EXTENSION_KIND = {
    ".pdf": "pdf",
    ".jpg": "jpeg", ".jpeg": "jpeg",
    ".png": "png",
    ".tif": "tiff", ".tiff": "tiff",
    ".doc": "word", ".docx": "word",
}
_KIND_LABEL = {"pdf": "PDF", "jpeg": "JPEG", "png": "PNG", "tiff": "TIFF", "word": "Word"}
_IMAGE_KINDS = {"jpeg", "png", "tiff"}


def read_limited(file: UploadFile, max_bytes: int) -> bytes:
    """Read the upload in chunks and stop as soon as it goes over the limit."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = file.file.read(CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File size must not exceed {max_bytes // (1024 * 1024)} MB",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def detect_kind(data: bytes) -> Optional[str]:
    """What the first bytes say the file is, or None when it is none of the supported types."""
    if b"%PDF" in data[:PDF_SCAN_BYTES]:
        return "pdf"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:4] in (b"II*\x00", b"MM\x00*"):
        return "tiff"
    if data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):  # old Word (OLE2) container
        return "word"
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if any(name.startswith("word/") for name in archive.namelist()):
                    return "word"
        except zipfile.BadZipFile:
            pass
    return None


def _mismatch(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def verify_file_type(data: bytes, content_type: Optional[str], filename: Optional[str]) -> str:
    """Reject files whose contents do not match what they claim to be; returns the detected kind.

    Only a clear mismatch is rejected: the contents do not look like the declared type, or they look
    like a different type than the file extension says. Unknown extensions are not judged.
    """
    declared = _CONTENT_TYPE_KIND.get(content_type or "")
    detected = detect_kind(data)

    if declared and detected != declared:
        label = _KIND_LABEL[declared]
        raise _mismatch(
            f"This file does not look like a real {label} file, so it was not uploaded. "
            f"Please upload the original {label} file."
        )

    extension = os.path.splitext(filename or "")[1].lower()
    from_extension = _EXTENSION_KIND.get(extension)
    if from_extension and detected and from_extension != detected:
        raise _mismatch(
            f"The file name ends in '{extension}' but the contents are a "
            f"{_KIND_LABEL[detected]} file. Please rename it correctly or upload the original file."
        )
    return detected or declared or ""


def check_image_size(data: bytes, kind: str) -> None:
    """Reject photos and scans that are huge in pixels (a small file can unpack to gigabytes)."""
    if kind not in _IMAGE_KINDS:
        return
    from PIL import Image

    limit = settings.UPLOAD_MAX_MEGAPIXELS * 1_000_000
    too_big = _mismatch(
        f"This image is too large ({settings.UPLOAD_MAX_MEGAPIXELS} megapixels is the most allowed). "
        "Please upload a smaller or compressed version."
    )
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with Image.open(io.BytesIO(data)) as image:  # reads the header only
                frames = min(getattr(image, "n_frames", 1), MAX_TIFF_FRAMES_CHECKED) if kind == "tiff" else 1
                for index in range(frames):
                    image.seek(index)
                    width, height = image.size
                    if width * height > limit:
                        raise too_big
    except HTTPException:
        raise
    except Image.DecompressionBombError:
        raise too_big
    except Exception:
        # A header Pillow cannot read is not a clear mismatch; the later steps deal with it.
        return


def check_daily_limit(
    db: Session,
    *,
    patient_id=None,
    medical_center_id=None,
) -> None:
    """Allow a patient or a medical center only so many uploads in any rolling 24 hours."""
    if (patient_id is None) == (medical_center_id is None):
        raise ValueError("Give either patient_id or medical_center_id")

    since = datetime.utcnow() - timedelta(hours=24)
    query = db.query(MedicalReport).filter(MedicalReport.uploaded_at >= since)
    if patient_id is not None:
        query = query.filter(MedicalReport.patient_id == patient_id, MedicalReport.upload_source == "patient")
        limit = settings.DAILY_UPLOAD_LIMIT_PATIENT
    else:
        query = query.filter(MedicalReport.medical_center_id == medical_center_id)
        limit = settings.DAILY_UPLOAD_LIMIT_CENTER

    if query.count() >= limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Daily upload limit reached ({limit} uploads in 24 hours). Please try again tomorrow.",
        )
