import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.database import Base


class PrescriptionReading(Base):
    """What the handwriting models read from a prescription, and its review by people.

    model_output is what the models produced and is never changed. items is the working copy that the
    patient may correct and a doctor verifies.

    status:
      pending      waiting to be read
      processing   being read
      unverified   read, not yet checked by a doctor (the patient may have corrected it)
      verified     checked and confirmed by a doctor
      failed       could not be read (error_message says why)
    """
    __tablename__ = "prescription_readings"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    report_id = Column(UUID(as_uuid=True), ForeignKey("medical_reports.id", ondelete="CASCADE"),
                       unique=True, nullable=False)
    status = Column(String, nullable=False, default="pending")
    error_message = Column(Text, nullable=True)
    model_version = Column(String, nullable=True)
    model_output = Column(JSONB, nullable=True)
    items = Column(JSONB, nullable=True)
    page_size = Column(JSONB, nullable=True)            # [width, height] of the page the boxes refer to
    processing_attempts = Column(Integer, nullable=False, default=0)
    processing_started_at = Column(DateTime, nullable=True)
    processed_at = Column(DateTime, nullable=True)
    edited_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    edited_at = Column(DateTime, nullable=True)
    verified_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    verified_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    medical_report = relationship("MedicalReport", back_populates="prescription_reading")
    verified_by = relationship("User", foreign_keys=[verified_by_user_id])
