import uuid
from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.modules.extraction.models import DocumentJob, ExtractedField, JobKind, JobStatus, LetterEvaluation

ACTIVE = (JobStatus.PENDING, JobStatus.PROCESSING)


def add_job(
    db: Session, document_id: uuid.UUID, kind: JobKind, attempt_no: int, run_after: datetime
) -> DocumentJob:
    job = DocumentJob(
        document_id=document_id,
        kind=kind,
        attempt_no=attempt_no,
        status=JobStatus.PENDING,
        run_after=run_after,
    )
    db.add(job)
    return job


def last_attempt_no(db: Session, document_id: uuid.UUID) -> int:
    query = select(func.max(DocumentJob.attempt_no)).where(DocumentJob.document_id == document_id)
    return db.scalar(query) or 0


def latest_job(db: Session, document_id: uuid.UUID) -> DocumentJob | None:
    query = (
        select(DocumentJob)
        .where(DocumentJob.document_id == document_id)
        .order_by(DocumentJob.attempt_no.desc())
        .limit(1)
    )
    return db.scalars(query).first()


def get_job(db: Session, job_id: uuid.UUID) -> DocumentJob | None:
    query = select(DocumentJob).where(DocumentJob.id == job_id).with_for_update()
    return db.scalars(query.execution_options(populate_existing=True)).first()


def claim_next(db: Session, now: datetime) -> DocumentJob | None:
    """The oldest due job, locked; other workers skip it (SKIP LOCKED)."""
    query = (
        select(DocumentJob)
        .where(
            DocumentJob.status == JobStatus.PENDING,
            DocumentJob.run_after <= now,
        )
        .order_by(DocumentJob.run_after)
        .limit(1)
        .with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
    )
    return db.scalars(query).first()


def stuck_jobs(db: Session, started_before: datetime) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """(job id, document id) of jobs processing since before the given time. Not locked:
    the worker locks the document, then the job, like every other writer."""
    query = select(DocumentJob.id, DocumentJob.document_id).where(
        DocumentJob.status == JobStatus.PROCESSING,
        DocumentJob.started_at < started_before,
    )
    return [(job_id, document_id) for job_id, document_id in db.execute(query)]


def list_fields(db: Session, document_ids: list[uuid.UUID]) -> list[ExtractedField]:
    query = (
        select(ExtractedField)
        .where(ExtractedField.document_id.in_(document_ids))
        .order_by(ExtractedField.document_id, ExtractedField.field_name)
    )
    return list(db.scalars(query))


def replace_fields(db: Session, document_id: uuid.UUID, rows: list[ExtractedField]) -> None:
    db.execute(delete(ExtractedField).where(ExtractedField.document_id == document_id))
    db.add_all(rows)


def add_field(db: Session, row: ExtractedField) -> ExtractedField:
    db.add(row)
    return row


def get_evaluation(db: Session, document_id: uuid.UUID) -> LetterEvaluation | None:
    return db.scalars(select(LetterEvaluation).where(LetterEvaluation.document_id == document_id)).first()


def replace_evaluation(db: Session, row: LetterEvaluation) -> None:
    db.execute(delete(LetterEvaluation).where(LetterEvaluation.document_id == row.document_id))
    db.add(row)


def delete_for_document(db: Session, document_id: uuid.UUID) -> None:
    db.execute(delete(LetterEvaluation).where(LetterEvaluation.document_id == document_id))
    db.execute(delete(ExtractedField).where(ExtractedField.document_id == document_id))
    db.execute(delete(DocumentJob).where(DocumentJob.document_id == document_id))
