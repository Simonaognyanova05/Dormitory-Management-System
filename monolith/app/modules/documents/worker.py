"""Background worker: sends uploaded documents to the OCR service, and motivational letters to
the AI evaluation service, and stores the results.

Run next to the web process:

    python -m app.modules.documents.worker
"""

import logging
import time
import uuid

from sqlalchemy.orm import Session

import app.models  # noqa: F401  (every model, so foreign keys to other modules' tables resolve)
from app.db import SessionLocal
from app.integrations.ai_evaluation import AiEvaluationClient, get_ai_evaluation_client
from app.integrations.errors import ServiceError
from app.integrations.ocr import OcrClient, get_ocr_client
from app.modules.documents import repository
from app.modules.documents.models import Document, ProcessingStatus
from app.modules.documents.storage import DocumentStorage, get_storage
from app.modules.extraction import service as extraction
from app.modules.extraction.models import DocumentJob, JobKind, JobStatus

log = logging.getLogger("documents.worker")

IDLE_SECONDS = 2


def _lock(db: Session, document_id: uuid.UUID, job_id: uuid.UUID) -> tuple[Document, DocumentJob] | None:
    """Lock the document, then the job, if both still exist and the job is still processing.

    The same order as deleting a document (document, application, jobs): taking the job
    first could deadlock with a student deleting the document at the same moment.
    """
    document = repository.get_document(db, document_id, for_update=True)
    job = extraction.current_job(db, job_id) if document is not None else None
    return (document, job) if job is not None else None


def _fail(db: Session, document: Document, job: DocumentJob, error: ServiceError) -> None:
    retried = extraction.fail(db, job, error.code, error.retryable, error.retry_after_seconds)
    document.processing_status = ProcessingStatus.PENDING if retried else ProcessingStatus.FAILED


def recover_stuck_jobs(db: Session) -> None:
    for job_id, document_id in extraction.stuck_jobs(db):
        locked = _lock(db, document_id, job_id)
        if locked is not None:
            _fail(db, *locked, ServiceError("worker", 500, "worker_stopped", "The worker stopped.", True))
        db.commit()


def run_once(
    db: Session, storage: DocumentStorage, ocr: OcrClient, letters: AiEvaluationClient
) -> bool:
    """Process one due job. False if there was none."""
    recover_stuck_jobs(db)

    job = extraction.claim_next(db)
    if job is None:
        db.commit()
        return False
    job_id, document_id, kind = job.id, job.document_id, job.kind
    db.commit()  # the job is "processing" now; nothing stays locked while the service runs

    locked = _lock(db, document_id, job_id)
    if locked is None:  # the document was deleted in the meantime
        db.rollback()
        return True
    document, _ = locked
    document.processing_status = ProcessingStatus.PROCESSING
    storage_key, doc_type, mime_type = document.storage_key, document.doc_type, document.mime_type
    filename = document.original_filename
    db.commit()

    result, error = None, None
    try:
        content = storage.read(storage_key)
        if kind == JobKind.LETTER_EVALUATION:
            result = letters.evaluate_letter(content, filename)
        else:
            result = ocr.process(str(document_id), doc_type, mime_type, content)
    except ServiceError as exc:
        error = exc
    except FileNotFoundError:
        error = ServiceError("storage", 500, "file_missing", "The stored file is missing.", False)
    except Exception as exc:  # e.g. an answer the client cannot read: fail now, do not leave it "processing"
        log.exception("%s call failed for document %s", kind, document_id)
        error = ServiceError(kind, 500, "unexpected_error", str(exc), False)

    locked = _lock(db, document_id, job_id)
    if locked is None:  # deleted, or given up on as stuck, while the service was running
        db.rollback()
        return True
    document, job = locked

    if error is not None:
        log.warning("%s failed for document %s: %s", kind, document_id, error)
        _fail(db, document, job, error)
    elif kind == JobKind.LETTER_EVALUATION:
        extraction.save_evaluation(db, document_id, result)
        extraction.finish(db, job, JobStatus.SUCCEEDED)
        document.processing_status = ProcessingStatus.SUCCEEDED
    else:
        issues: dict[str, list[str]] = {}
        for issue in result.field_issues:
            issues.setdefault(issue.field, []).append(issue.code)
        extraction.save_result(db, document_id, result.fields, issues)
        # OCR read the fields of the declared type, but recognised another kind of document.
        mismatch = "document_type_mismatch" if result.detected_type != doc_type else None
        partial = result.status != "completed" or mismatch is not None
        extraction.finish(db, job, JobStatus.PARTIAL if partial else JobStatus.SUCCEEDED, mismatch)
        document.processing_status = ProcessingStatus.PARTIAL if partial else ProcessingStatus.SUCCEEDED
    db.commit()
    return True


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    storage, ocr, letters = get_storage(), get_ocr_client(), get_ai_evaluation_client()
    log.info("Worker started")
    try:
        while True:
            try:
                with SessionLocal() as db:
                    worked = run_once(db, storage, ocr, letters)
            except Exception:
                # A job left in processing is picked up again by recover_stuck_jobs.
                log.exception("Worker step failed")
                worked = False
            if not worked:
                time.sleep(IDLE_SECONDS)
    except KeyboardInterrupt:
        log.info("Worker stopped")
    finally:
        ocr.close()
        letters.close()


if __name__ == "__main__":
    main()
