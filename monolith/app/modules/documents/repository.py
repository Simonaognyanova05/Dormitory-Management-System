import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.modules.documents.models import Document


def add_document(db: Session, document: Document) -> Document:
    db.add(document)
    db.flush()
    db.refresh(document)
    return document


def get_document(db: Session, document_id: uuid.UUID, for_update: bool = False) -> Document | None:
    query = select(Document).where(Document.id == document_id)
    if for_update:
        query = query.with_for_update().execution_options(populate_existing=True)
    return db.scalars(query).first()


def list_documents(db: Session, application_id: uuid.UUID) -> list[Document]:
    query = (
        select(Document)
        .where(Document.application_id == application_id)
        .order_by(Document.uploaded_at, Document.id)
    )
    return list(db.scalars(query))


def delete_document(db: Session, document_id: uuid.UUID) -> None:
    db.execute(delete(Document).where(Document.id == document_id))
