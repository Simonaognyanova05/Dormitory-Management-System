import uuid
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status

from app.config import get_settings
from app.modules.documents.models import DocumentType
from app.modules.documents.schemas import ConfirmFields, DocumentOut, EvaluationOut, FieldOut
from app.modules.documents.service import DocumentService
from app.modules.documents.storage import DocumentStorage, get_storage
from app.modules.identity.dependencies import AdminOnly, DbSession, LoggedIn

router = APIRouter(tags=["documents"])

Storage = Annotated[DocumentStorage, Depends(get_storage)]

ERRORS = {
    401: {"description": "Not logged in"},
    403: {"description": "Not allowed for this role, or wrong CSRF token"},
    404: {"description": "No such document, or the user may not see it"},
}


@router.post(
    "/applications/{application_id}/documents",
    status_code=status.HTTP_201_CREATED,
    response_model=DocumentOut,
    responses={**ERRORS, 409: {"description": "not_editable"}, 413: {}, 415: {}},
)
def upload_document(
    application_id: uuid.UUID,
    doc_type: Annotated[DocumentType, Form()],
    file: Annotated[UploadFile, File()],
    current: LoggedIn,
    db: DbSession,
    storage: Storage,
):
    """Upload a PDF, JPG or PNG (student). Certificates and placement orders are read automatically."""
    # Read at most one byte over the limit; the service rejects anything larger.
    content = file.file.read(get_settings().max_upload_mb * 1024 * 1024 + 1)
    service = DocumentService(db, storage)
    document = service.upload(current.user, application_id, doc_type, file.filename or "", content)
    return service.out([document])[0]


@router.get(
    "/applications/{application_id}/documents", response_model=list[DocumentOut], responses=ERRORS
)
def list_documents(application_id: uuid.UUID, current: LoggedIn, db: DbSession, storage: Storage):
    service = DocumentService(db, storage)
    return service.out(service.list_for(current.user, application_id))


@router.get("/documents/{document_id}", response_model=DocumentOut, responses=ERRORS)
def get_document(document_id: uuid.UUID, current: LoggedIn, db: DbSession, storage: Storage):
    """The document's details, including how far its automatic reading is."""
    service = DocumentService(db, storage)
    return service.out([service.get(current.user, document_id)])[0]


@router.get("/documents/{document_id}/file", responses=ERRORS)
def download_document(document_id: uuid.UUID, current: LoggedIn, db: DbSession, storage: Storage):
    """The original file, only after the access check (AC-09)."""
    document, content = DocumentService(db, storage).read_file(current.user, document_id)
    return Response(
        content,
        media_type=document.mime_type,
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{quote(document.original_filename)}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete(
    "/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={**ERRORS, 409: {"description": "not_editable"}},
)
def delete_document(document_id: uuid.UUID, current: LoggedIn, db: DbSession, storage: Storage):
    DocumentService(db, storage).delete(current.user, document_id)


@router.post(
    "/documents/{document_id}/extraction",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=DocumentOut,
    responses={**ERRORS, 409: {"description": "already_running, not_extractable or not_editable"}},
)
def start_extraction(document_id: uuid.UUID, current: LoggedIn, db: DbSession, storage: Storage):
    """Read the document automatically: on request, or again after a failure (student)."""
    service = DocumentService(db, storage)
    return service.out([service.start_extraction(current.user, document_id)])[0]


@router.get("/documents/{document_id}/evaluation", response_model=EvaluationOut, responses=ERRORS)
def get_evaluation(document_id: uuid.UUID, current: AdminOnly, db: DbSession, storage: Storage):
    """The AI evaluation of a motivational letter. An aid, not a decision."""
    return DocumentService(db, storage).evaluation(current.user, document_id)


@router.get("/documents/{document_id}/fields", response_model=list[FieldOut], responses=ERRORS)
def get_fields(document_id: uuid.UUID, current: LoggedIn, db: DbSession, storage: Storage):
    """Extracted and confirmed values of every field of the document."""
    return DocumentService(db, storage).fields(current.user, document_id)


@router.put(
    "/documents/{document_id}/fields",
    response_model=list[FieldOut],
    responses={**ERRORS, 409: {"description": "already_running or not_editable"}, 422: {}},
)
def confirm_fields(
    document_id: uuid.UUID, data: ConfirmFields, current: LoggedIn, db: DbSession, storage: Storage
):
    """Confirm or correct the values (student). Values for the profile are copied to it."""
    return DocumentService(db, storage).confirm_fields(current.user, document_id, data.fields)
