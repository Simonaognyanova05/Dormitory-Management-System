"""Per document type: whether it is read automatically and which fields it has (architecture 4.1.2)."""

import re
from datetime import date
from enum import StrEnum

from app.modules.documents.models import DocumentType
from app.modules.extraction.models import JobKind


class Extraction(StrEnum):
    REQUIRED = "required"  # a job starts on upload
    ON_REQUEST = "on_request"  # a job starts when the student asks for it
    NEVER = "never"


EXTRACTION = {
    DocumentType.STUDENT_STATUS_CERTIFICATE: Extraction.REQUIRED,
    DocumentType.PLACEMENT_ORDER: Extraction.REQUIRED,
    # Meant to be ON_REQUEST (FR-17, FR-18), but the OCR service does not support them yet
    # (it answers 422 unsupported_document_type). Their values are entered by hand until then.
    DocumentType.PLACEMENT_FORM: Extraction.NEVER,
    DocumentType.ADDRESS_REGISTRATION: Extraction.NEVER,
    DocumentType.MEDICAL: Extraction.NEVER,  # never leaves the monolith (FR-19)
    DocumentType.MOTIVATIONAL_LETTER: Extraction.REQUIRED,
}

# Which service reads the document: the AI evaluation service scores letters, OCR reads the rest.
JOB_KINDS = {DocumentType.MOTIVATIONAL_LETTER: JobKind.LETTER_EVALUATION}

FIELDS: dict[str, tuple[str, ...]] = {
    DocumentType.STUDENT_STATUS_CERTIFICATE: ("full_name", "faculty_number", "specialty", "course"),
    DocumentType.PLACEMENT_ORDER: ("order_number", "order_date", "dormitory", "room"),
    DocumentType.PLACEMENT_FORM: ("full_name", "phone", "permanent_address"),
    DocumentType.ADDRESS_REGISTRATION: ("city", "address_line"),
}

# Confirmed values that also go into the student's profile.
PROFILE_FIELDS: dict[str, tuple[str, ...]] = {
    DocumentType.STUDENT_STATUS_CERTIFICATE: ("faculty_number", "specialty", "course"),
    DocumentType.PLACEMENT_FORM: ("phone", "permanent_address"),
}

SENSITIVE = frozenset({DocumentType.MEDICAL})

# Accepted files: the content decides the type; the extension must agree (FR-12).
MIME_TYPES = {
    "application/pdf": (b"%PDF-", (".pdf",)),
    "image/png": (b"\x89PNG\r\n\x1a\n", (".png",)),
    "image/jpeg": (b"\xff\xd8\xff", (".jpg", ".jpeg")),
}


def sniff_mime_type(content: bytes, filename: str) -> str | None:
    """The file's real type if it is a supported one and the extension matches, else None."""
    extension = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    for mime_type, (magic, extensions) in MIME_TYPES.items():
        if content.startswith(magic):
            return mime_type if extension in extensions else None
    return None


def _text(limit: int):
    def check(value: str) -> str:
        if len(value) > limit:
            raise ValueError(f"At most {limit} characters.")
        return value

    return check


def _faculty_number(value: str) -> str:
    if not re.fullmatch(r"[0-9A-Za-z]{5,12}", value):
        raise ValueError("5 to 12 letters and digits.")
    return value


def _course(value: str) -> str:
    if not value.isdigit() or not 1 <= int(value) <= 6:
        raise ValueError("A whole number from 1 to 6.")
    return str(int(value))


def _date(value: str) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise ValueError("A date as YYYY-MM-DD.") from None


def _phone(value: str) -> str:
    digits = re.sub(r"[\s\-()./]", "", value)
    if not re.fullmatch(r"\+?\d{7,15}", digits) or len(value) > 32:
        raise ValueError("7 to 15 digits, at most 32 characters.")
    return value


# Format rules for confirmed values (architecture 5.2, algorithm A3).
VALIDATORS = {
    "full_name": _text(200),
    "faculty_number": _faculty_number,
    "specialty": _text(200),
    "course": _course,
    "order_number": _text(200),
    "order_date": _date,
    "dormitory": _text(200),
    "room": _text(200),
    "phone": _phone,
    "permanent_address": _text(300),
    "city": _text(200),
    "address_line": _text(200),
}
