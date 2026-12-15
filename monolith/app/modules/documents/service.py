"""Documents: upload, storage, access and the values extracted from them (FR-12 to FR-23)."""

import hashlib
import logging
import uuid
from pathlib import PurePath

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.common.errors import ApiError, Conflict, NotFound
from app.config import get_settings
from app.integrations.ai_evaluation import CONDITIONS, CRITERIA
from app.modules.applications import service as applications_service
from app.modules.documents import repository
from app.modules.documents.models import Document, DocumentType, ProcessingStatus, ReviewStatus
from app.modules.documents.schemas import DocumentOut, EvaluationOut, FieldOut, FieldValue
from app.modules.documents.storage import DocumentStorage
from app.modules.documents.types import (
    EXTRACTION,
    FIELDS,
    JOB_KINDS,
    PROFILE_FIELDS,
    SENSITIVE,
    VALIDATORS,
    Extraction,
    InvalidValue,
    sniff_mime_type,
)
from app.modules.extraction import service as extraction
from app.modules.extraction.models import JobKind
from app.modules.identity import service as identity_service
from app.modules.identity.models import Role, User


log = logging.getLogger("documents")


class FileTooLarge(ApiError):
    def __init__(self, limit_mb: int) -> None:
        super().__init__(413, "file_too_large", f"The file is larger than {limit_mb} MB.")


class LetterNotPdf(ApiError):
    def __init__(self) -> None:
        super().__init__(415, "unsupported_file", "Upload the motivational letter as a PDF.")


class UnsupportedFile(ApiError):
    def __init__(self) -> None:
        super().__init__(
            415, "unsupported_file", "Upload a PDF, JPG or PNG file whose extension matches its content."
        )


def _not_found() -> NotFound:
    return NotFound("Document not found.")


def _not_editable(status: str) -> Conflict:
    return Conflict(
        "not_editable",
        f"Documents cannot be changed while the application is '{status}'.",
        {"status": status},
    )


class DocumentService:
    def __init__(self, db: Session, storage: DocumentStorage) -> None:
        self.db = db
        self.storage = storage
        self.applications = applications_service.ApplicationService(db)

    # Access (architecture 5.2, A4)

    def _get(self, actor: User, document_id: uuid.UUID, for_update: bool = False) -> Document:
        """The document if the actor may see it; otherwise 404, so its existence is not revealed."""
        document = repository.get_document(self.db, document_id, for_update=for_update)
        if document is None:
            raise _not_found()
        try:
            self.applications.get_for(actor, document.application_id)
        except NotFound:
            raise _not_found() from None
        if document.doc_type in SENSITIVE and actor.role == Role.ADMIN and not actor.can_view_medical:
            raise _not_found()
        return document

    def _get_editable(self, actor: User, document_id: uuid.UUID) -> Document:
        """A document the student may still change: their own, in an editable application."""
        if actor.role != Role.STUDENT:
            raise applications_service.StudentsOnly()
        document = self._get(actor, document_id, for_update=True)
        application = self.applications.get_for(actor, document.application_id, for_update=True)
        if application.status not in applications_service.EDITABLE_STATUSES:
            raise _not_editable(application.status)
        return document

    # Use cases

    def upload(
        self, actor: User, application_id: uuid.UUID, doc_type: DocumentType, filename: str, content: bytes
    ) -> Document:
        if actor.role != Role.STUDENT:
            raise applications_service.StudentsOnly()
        application = self.applications.get_for(actor, application_id, for_update=True)
        if application.status not in applications_service.EDITABLE_STATUSES:
            raise _not_editable(application.status)

        limit_mb = get_settings().max_upload_mb
        if len(content) > limit_mb * 1024 * 1024:
            raise FileTooLarge(limit_mb)
        filename = PurePath(filename.replace("\\", "/")).name[:255] or "document"
        mime_type = sniff_mime_type(content, filename)
        if mime_type is None:
            raise UnsupportedFile()
        if doc_type == DocumentType.MOTIVATIONAL_LETTER and mime_type != "application/pdf":
            raise LetterNotPdf()

        extraction_mode = EXTRACTION[doc_type]
        status = {
            Extraction.REQUIRED: ProcessingStatus.PENDING,
            Extraction.ON_REQUEST: ProcessingStatus.NOT_STARTED,
            Extraction.NEVER: ProcessingStatus.NOT_APPLICABLE,
        }[extraction_mode]

        # The file is written first; if the database part fails, it is removed again (NFR-06).
        key = self.storage.save(content)
        try:
            document = repository.add_document(
                self.db,
                Document(
                    application_id=application.id,
                    doc_type=doc_type,
                    original_filename=filename,
                    storage_key=key,
                    mime_type=mime_type,
                    size_bytes=len(content),
                    sha256=hashlib.sha256(content).hexdigest(),
                    review_status=ReviewStatus.PENDING,
                    processing_status=status,
                ),
            )
            if extraction_mode == Extraction.REQUIRED:
                extraction.enqueue(self.db, document.id, JOB_KINDS.get(doc_type, JobKind.OCR))
            self.db.commit()
        except Exception:
            self.db.rollback()
            self.storage.delete(key)
            raise
        return document

    def list_for(self, actor: User, application_id: uuid.UUID) -> list[Document]:
        self.applications.get_for(actor, application_id)
        return [
            d
            for d in repository.list_documents(self.db, application_id)
            if d.doc_type not in SENSITIVE or actor.role == Role.STUDENT or actor.can_view_medical
        ]

    def get(self, actor: User, document_id: uuid.UUID) -> Document:
        return self._get(actor, document_id)

    def read_file(self, actor: User, document_id: uuid.UUID) -> tuple[Document, bytes]:
        document = self._get(actor, document_id)
        return document, self.storage.read(document.storage_key)

    def delete(self, actor: User, document_id: uuid.UUID) -> None:
        document = self._get_editable(actor, document_id)
        extraction.delete_for_document(self.db, document.id)
        repository.delete_document(self.db, document.id)
        self.db.commit()
        try:
            self.storage.delete(document.storage_key)
        except OSError:
            # Already deleted for the user; on Windows a file someone has open cannot be removed.
            log.warning("Could not remove the file of deleted document %s", document.id, exc_info=True)

    def start_extraction(self, actor: User, document_id: uuid.UUID) -> Document:
        """Start an on-request extraction, or try again after a failure."""
        document = self._get_editable(actor, document_id)
        if EXTRACTION[document.doc_type] == Extraction.NEVER:
            raise Conflict("not_extractable", "This document type is not read automatically.")
        if extraction.is_running(self.db, document.id):
            raise Conflict("already_running", "The document is already being read.")
        extraction.enqueue(self.db, document.id, JOB_KINDS.get(document.doc_type, JobKind.OCR))
        document.processing_status = ProcessingStatus.PENDING
        self.db.commit()
        return document

    def evaluation(self, actor: User, document_id: uuid.UUID) -> EvaluationOut:
        document = self._get(actor, document_id)
        row = extraction.evaluation_of(self.db, document.id)
        if row is None:
            raise NotFound("This document has no evaluation.")
        out = EvaluationOut.model_validate(row)
        # JSONB keeps no key order: show them in the order the service defines them.
        out.scores = _ordered(out.scores, CRITERIA)
        out.eligibility = _ordered(out.eligibility, CONDITIONS)
        return out

    def fields(self, actor: User, document_id: uuid.UUID) -> list[FieldOut]:
        document = self._get(actor, document_id)
        return self._fields_out(document)

    def confirm_fields(self, actor: User, document_id: uuid.UUID, values: list[FieldValue]) -> list[FieldOut]:
        """Save the checked values (FR-21, FR-22) and copy profile data to the student's profile."""
        document = self._get_editable(actor, document_id)
        names = FIELDS.get(document.doc_type, ())
        if not names:
            raise Conflict("not_extractable", "This document type has no fields.")
        if extraction.is_running(self.db, document.id):
            raise Conflict("already_running", "Wait until the document has been read.")

        clean: dict[str, str] = {}
        problems = []
        for item in values:
            value = item.value.strip()
            if item.name not in names:
                problems.append({"field": item.name, "code": "unknown_field", "message": "Not a field of this document."})
            elif not value:
                problems.append({"field": item.name, "code": "required", "message": "Enter a value."})
            else:
                try:
                    clean[item.name] = VALIDATORS[item.name](value)
                except InvalidValue as error:
                    problems.append(
                        {"field": item.name, "code": error.code, "message": str(error), "params": error.params}
                    )
        if problems:
            raise ApiError(422, "validation_error", "Invalid input.", {"fields": problems})

        try:
            extraction.confirm(self.db, document.id, clean, actor.id)
            profile_changes = {
                name: int(value) if name == "course" else value
                for name, value in clean.items()
                if name in PROFILE_FIELDS.get(document.doc_type, ())
            }
            if profile_changes:
                identity_service.update_student_details(self.db, actor.id, profile_changes)
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise Conflict(
                "faculty_number_taken", "This faculty number belongs to another student."
            ) from None
        return self._fields_out(document)

    # Views

    def out(self, documents: list[Document]) -> list[DocumentOut]:
        rows = extraction.fields_of(self.db, [d.id for d in documents])
        return [
            DocumentOut(
                id=d.id,
                application_id=d.application_id,
                doc_type=d.doc_type,
                original_filename=d.original_filename,
                mime_type=d.mime_type,
                size_bytes=d.size_bytes,
                uploaded_at=d.uploaded_at,
                review_status=d.review_status,
                processing_status=d.processing_status,
                extraction_error=extraction.last_error(self.db, d.id)
                if d.processing_status == ProcessingStatus.FAILED
                else None,
                extraction_warning=extraction.last_warning(self.db, d.id)
                if d.processing_status == ProcessingStatus.PARTIAL
                else None,
                fields_confirmed=extraction.all_confirmed(rows[d.id], FIELDS.get(d.doc_type, ())),
            )
            for d in documents
        ]

    def _fields_out(self, document: Document) -> list[FieldOut]:
        rows = {r.field_name: r for r in extraction.fields_of(self.db, [document.id])[document.id]}
        out = []
        for name in FIELDS.get(document.doc_type, ()):
            row = rows.get(name)
            out.append(
                FieldOut(
                    name=name,
                    extracted_value=row.extracted_value if row else None,
                    confirmed_value=row.confirmed_value if row else None,
                    state=row.state if row else None,
                    issues=list(row.issue_codes) if row else [],
                )
            )
        return out


def confirmed_document_types(db: Session, application_id: uuid.UUID) -> set[str]:
    """Document types of this application that are uploaded and, if they have fields, confirmed.

    Used by the applications module before submission (FR-07, FR-21). A document
    marked needs_replacement does not count, nor one being read again: the new values
    would replace the confirmed ones after submission.
    """
    documents = [
        d
        for d in repository.list_documents(db, application_id)
        if d.review_status != ReviewStatus.NEEDS_REPLACEMENT
        and d.processing_status not in (ProcessingStatus.PENDING, ProcessingStatus.PROCESSING)
    ]
    rows = extraction.fields_of(db, [d.id for d in documents])
    return {
        d.doc_type
        for d in documents
        if extraction.all_confirmed(rows[d.id], FIELDS.get(d.doc_type, ()))
    }


def _ordered(items: dict, order: tuple[str, ...]) -> dict:
    rank = {key: i for i, key in enumerate(order)}
    return dict(sorted(items.items(), key=lambda item: rank.get(item[0], len(order))))
