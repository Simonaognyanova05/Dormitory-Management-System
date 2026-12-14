"""OCR and letter evaluation jobs, their results, and confirmed values. The caller (the documents
module) commits.

A job is one attempt. A retryable failure adds the next attempt with a delay;
after MAX_ATTEMPTS in a run the document is marked failed and the student can enter
the values by hand or start a new run (NFR-03, AC-05). Each run takes its own block of
MAX_ATTEMPTS attempt numbers (1-3, 4-6, ...), so attempt_no shows how far into its run
an attempt is.
"""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.integrations import ai_evaluation
from app.modules.extraction import repository
from app.modules.extraction.models import (
    DocumentJob,
    ExtractedField,
    FieldState,
    JobKind,
    JobStatus,
    LetterEvaluation,
)

MAX_ATTEMPTS = 3
RETRY_DELAYS = (timedelta(seconds=5), timedelta(seconds=20))
STUCK_AFTER = timedelta(minutes=2)
CONFIRMED_STATES = (FieldState.CONFIRMED, FieldState.CORRECTED)


def enqueue(db: Session, document_id: uuid.UUID, kind: JobKind = JobKind.OCR) -> DocumentJob:
    """Start a new run: its first attempt takes the next free block of attempt numbers."""
    last = repository.last_attempt_no(db, document_id)
    first_of_next_block = -(-last // MAX_ATTEMPTS) * MAX_ATTEMPTS + 1
    return repository.add_job(db, document_id, kind, first_of_next_block, datetime.now(UTC))


def is_running(db: Session, document_id: uuid.UUID) -> bool:
    job = repository.latest_job(db, document_id)
    return job is not None and job.status in repository.ACTIVE


def last_error(db: Session, document_id: uuid.UUID) -> str | None:
    job = repository.latest_job(db, document_id)
    return job.error_code if job is not None and job.status == JobStatus.FAILED else None


def last_warning(db: Session, document_id: uuid.UUID) -> str | None:
    job = repository.latest_job(db, document_id)
    return job.error_code if job is not None and job.status == JobStatus.PARTIAL else None


def claim_next(db: Session) -> DocumentJob | None:
    job = repository.claim_next(db, datetime.now(UTC))
    if job is not None:
        job.status = JobStatus.PROCESSING
        job.started_at = datetime.now(UTC)
    return job


def current_job(db: Session, job_id: uuid.UUID) -> DocumentJob | None:
    """The job, locked, if it still exists and is still being processed."""
    job = repository.get_job(db, job_id)
    return job if job is not None and job.status == JobStatus.PROCESSING else None


def finish(db: Session, job: DocumentJob, status: JobStatus, error_code: str | None = None) -> None:
    job.status = status
    job.error_code = error_code
    job.finished_at = datetime.now(UTC)


def fail(
    db: Session, job: DocumentJob, error_code: str, retryable: bool, retry_after: float | None
) -> bool:
    """Mark the attempt failed; add the next one if allowed. True if another attempt follows."""
    finish(db, job, JobStatus.FAILED, error_code)
    attempt_in_run = (job.attempt_no - 1) % MAX_ATTEMPTS + 1
    if not retryable or attempt_in_run >= MAX_ATTEMPTS:
        return False
    delay = RETRY_DELAYS[attempt_in_run - 1]
    if retry_after is not None:
        delay = max(delay, timedelta(seconds=retry_after))
    run_after = datetime.now(UTC) + delay
    repository.add_job(db, job.document_id, job.kind, job.attempt_no + 1, run_after)
    return True


def stuck_jobs(db: Session) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """(job id, document id) of jobs whose worker stopped mid-way (crash, restart)."""
    return repository.stuck_jobs(db, datetime.now(UTC) - STUCK_AFTER)


def save_result(
    db: Session, document_id: uuid.UUID, fields: dict[str, object], issues: dict[str, list[str]]
) -> None:
    """Store a new extraction, replacing the values of an earlier one."""
    repository.replace_fields(
        db,
        document_id,
        [
            ExtractedField(
                document_id=document_id,
                field_name=name,
                extracted_value=None if value is None else str(value),
                issue_codes=issues.get(name, []),
                state=FieldState.EXTRACTED,
            )
            for name, value in fields.items()
        ],
    )


def save_evaluation(
    db: Session, document_id: uuid.UUID, result: ai_evaluation.LetterEvaluation
) -> None:
    """Store a letter's evaluation, replacing an earlier one."""
    data = result.model_dump(mode="json")
    repository.replace_evaluation(
        db,
        LetterEvaluation(
            document_id=document_id,
            overall_score=result.overall_score,
            eligibility_result=result.eligibility_result,
            scores=data["evaluation"],
            eligibility=data["eligibility"],
        ),
    )


def evaluation_of(db: Session, document_id: uuid.UUID) -> LetterEvaluation | None:
    return repository.get_evaluation(db, document_id)


def fields_of(db: Session, document_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[ExtractedField]]:
    found: dict[uuid.UUID, list[ExtractedField]] = {i: [] for i in document_ids}
    for row in repository.list_fields(db, document_ids):
        found[row.document_id].append(row)
    return found


def confirm(
    db: Session, document_id: uuid.UUID, values: dict[str, str], actor_id: uuid.UUID
) -> None:
    """Save the values the student checked. A field without an extracted value is added (manual entry)."""
    rows = {row.field_name: row for row in fields_of(db, [document_id])[document_id]}
    now = datetime.now(UTC)
    for name, value in values.items():
        row = rows.get(name)
        if row is None:
            row = repository.add_field(
                db, ExtractedField(document_id=document_id, field_name=name, issue_codes=[])
            )
        row.confirmed_value = value
        row.state = FieldState.CONFIRMED if value == row.extracted_value else FieldState.CORRECTED
        row.confirmed_by = actor_id
        row.confirmed_at = now


def all_confirmed(rows: list[ExtractedField], names: tuple[str, ...]) -> bool:
    confirmed = {row.field_name for row in rows if row.state in CONFIRMED_STATES}
    return set(names) <= confirmed


def delete_for_document(db: Session, document_id: uuid.UUID) -> None:
    repository.delete_for_document(db, document_id)
