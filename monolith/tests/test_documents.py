"""Tests for document checks, extraction jobs and the worker. No database or other services:
the repositories are in-memory fakes and the OCR and AI evaluation services are httpx mocks."""

import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.integrations.ai_evaluation import AiEvaluationClient
from app.integrations.ocr import OcrClient
from app.modules.documents import repository as documents_repo
from app.modules.documents import service as documents_service
from app.modules.documents import worker
from app.modules.documents.models import Document, ProcessingStatus
from app.modules.documents.storage import DocumentStorage
from app.modules.documents.types import VALIDATORS, InvalidValue, sniff_mime_type
from app.modules.extraction import repository as extraction_repo
from app.modules.extraction import service as extraction
from app.modules.extraction.models import DocumentJob, ExtractedField, FieldState, JobKind, JobStatus

PDF = b"%PDF-1.4 test"
PNG = b"\x89PNG\r\n\x1a\n rest"
JPEG = b"\xff\xd8\xff\xe0 rest"


# File and value checks


@pytest.mark.parametrize(
    "content,filename,expected",
    [
        (PDF, "certificate.pdf", "application/pdf"),
        (PNG, "scan.PNG", "image/png"),
        (JPEG, "photo.jpeg", "image/jpeg"),
        (PNG, "scan.pdf", None),  # extension does not match the content
        (b"MZ\x90\x00", "virus.pdf", None),  # not a supported file at all
        (PDF, "no-extension", None),
    ],
)
def test_file_type_comes_from_content_and_extension(content, filename, expected):
    assert sniff_mime_type(content, filename) == expected


@pytest.mark.parametrize(
    "field,value,expected",
    [
        ("course", "03", "3"),
        ("order_date", "2026-09-01", "2026-09-01"),
        ("faculty_number", "121220045", "121220045"),
        ("phone", "+359 888 123-456", "+359 888 123-456"),
    ],
)
def test_valid_values(field, value, expected):
    assert VALIDATORS[field](value) == expected


@pytest.mark.parametrize(
    "field,value,code",
    [("course", "7", "course_range"), ("course", "two", "course_range"), ("order_date", "01.09.2026", "date_format"),
     ("faculty_number", "12-34", "faculty_number_format"), ("phone", "12345", "phone_format"),
     ("phone", "1 2 3 4 5 6 7 8 9 0 1 2 3 4 5 6 7", "phone_format"), ("full_name", "x" * 201, "string_too_long")],
)
def test_invalid_values(field, value, code):
    with pytest.raises(InvalidValue) as info:
        VALIDATORS[field](value)
    assert info.value.code == code


# In-memory repositories


class Store:
    def __init__(self) -> None:
        self.documents: dict[uuid.UUID, Document] = {}
        self.jobs: list[DocumentJob] = []
        self.fields: list[ExtractedField] = []
        self.evaluations: dict[uuid.UUID, object] = {}

    def add_document(self, storage: DocumentStorage, content: bytes = PDF, application_id=None,
                     doc_type="student_status_certificate") -> Document:
        document = Document(
            id=uuid.uuid4(),
            application_id=application_id or uuid.uuid4(),
            doc_type=doc_type,
            original_filename="c.pdf",
            storage_key=storage.save(content),
            mime_type="application/pdf",
            size_bytes=len(content),
            sha256="-",
            review_status="pending",
            processing_status=ProcessingStatus.PENDING,
        )
        self.documents[document.id] = document
        return document

    # documents.repository

    def get_document(self, db, document_id, for_update=False):
        return self.documents.get(document_id)

    def list_documents(self, db, application_id):
        return [d for d in self.documents.values() if d.application_id == application_id]

    # extraction.repository

    def add_job(self, db, document_id, kind, attempt_no, run_after):
        job = DocumentJob(id=uuid.uuid4(), document_id=document_id, kind=kind,
                          attempt_no=attempt_no, status=JobStatus.PENDING, run_after=run_after)
        self.jobs.append(job)
        return job

    def last_attempt_no(self, db, document_id):
        return max((j.attempt_no for j in self.jobs if j.document_id == document_id), default=0)

    def latest_job(self, db, document_id):
        jobs = [j for j in self.jobs if j.document_id == document_id]
        return max(jobs, key=lambda j: j.attempt_no, default=None)

    def get_job(self, db, job_id):
        return next((j for j in self.jobs if j.id == job_id), None)

    def claim_next(self, db, now):
        due = [j for j in self.jobs if j.status == JobStatus.PENDING and j.run_after <= now]
        return min(due, key=lambda j: j.run_after, default=None)

    def stuck_jobs(self, db, started_before):
        return [(j.id, j.document_id) for j in self.jobs
                if j.status == JobStatus.PROCESSING and j.started_at < started_before]

    def list_fields(self, db, document_ids):
        return [f for f in self.fields if f.document_id in document_ids]

    def replace_fields(self, db, document_id, rows):
        self.fields = [f for f in self.fields if f.document_id != document_id] + rows

    def add_field(self, db, row):
        self.fields.append(row)
        return row

    def get_evaluation(self, db, document_id):
        return self.evaluations.get(document_id)

    def replace_evaluation(self, db, row):
        self.evaluations[row.document_id] = row

    def delete_for_document(self, db, document_id):
        self.evaluations.pop(document_id, None)
        self.fields = [f for f in self.fields if f.document_id != document_id]
        self.jobs = [j for j in self.jobs if j.document_id != document_id]


class FakeDb:
    def commit(self): ...

    def rollback(self): ...


@pytest.fixture
def store(monkeypatch) -> Store:
    fake = Store()
    monkeypatch.setattr(documents_repo, "get_document", fake.get_document)
    monkeypatch.setattr(documents_repo, "list_documents", fake.list_documents)
    for name in ("add_job", "last_attempt_no", "latest_job", "get_job", "claim_next",
                 "stuck_jobs", "list_fields", "replace_fields", "add_field", "get_evaluation",
                 "replace_evaluation", "delete_for_document"):
        monkeypatch.setattr(extraction_repo, name, getattr(fake, name))
    return fake


@pytest.fixture
def storage(tmp_path) -> DocumentStorage:
    return DocumentStorage(tmp_path)


def ocr_returning(status_code: int, body: dict, calls: list | None = None) -> OcrClient:
    def handler(request: httpx.Request) -> httpx.Response:
        if calls is not None:
            calls.append(request)
        return httpx.Response(status_code, json=body)

    return OcrClient("http://ocr", "token", 5, transport=httpx.MockTransport(handler))


def letters_returning(status_code: int, body: dict) -> AiEvaluationClient:
    transport = httpx.MockTransport(lambda request: httpx.Response(status_code, json=body))
    return AiEvaluationClient("http://ai", "token", 5, transport=transport)


NO_LETTERS = letters_returning(500, {})

LETTER_RESULT = {
    "evaluation": {"clarity": {"criterion": "Яснота", "score": 4.0, "confidence": 0.8}},
    "overall_score": 4.0,
    "eligibility": {"residence": {"requirement": "Местоживеене", "status": "met", "description": "-"}},
    "eligibility_result": "manual_review",
}


def certificate_result(document: Document, partial: bool = False) -> dict:
    return {
        "documentId": str(document.id),
        "documentType": "student_certificate",
        "detectedDocumentType": "student_certificate",
        "status": "partial" if partial else "completed",
        "fields": {"fullName": "Иван Петров", "facultyNumber": "121220045",
                   "specialty": None if partial else "КСТ", "yearOfStudy": 2},
        "fieldIssues": [{"field": "specialty", "code": "missing", "message": "-"}] if partial else [],
        "warnings": [],
        "requiresManualReview": partial,
    }


def ocr_error(code: str, retryable: bool, status_code: int = 503) -> OcrClient:
    return ocr_returning(status_code, {"error": {"code": code, "message": "-", "retryable": retryable, "details": {}}})


# Retry policy


def test_retryable_failures_are_tried_three_times_with_growing_delays(store, storage):
    document = store.add_document(storage)
    job = extraction.enqueue(FakeDb(), document.id)
    delays = []
    for _ in range(3):
        job.status = JobStatus.PROCESSING
        before = datetime.now(UTC)
        retried = extraction.fail(FakeDb(), job, "provider_unavailable", True, None)
        if retried:
            job = store.jobs[-1]
            delays.append(round((job.run_after - before).total_seconds()))

    assert delays == [5, 20]
    assert not retried
    assert [j.attempt_no for j in store.jobs] == [1, 2, 3]


def test_a_new_run_gets_its_own_retries(store, storage):
    document = store.add_document(storage)
    extraction.finish(FakeDb(), extraction.enqueue(FakeDb(), document.id), JobStatus.SUCCEEDED)

    job = extraction.enqueue(FakeDb(), document.id)  # "Read again" after a successful read
    for _ in range(3):
        retried = extraction.fail(FakeDb(), job, "provider_unavailable", True, None)
        job = store.jobs[-1]

    assert not retried
    assert [j.attempt_no for j in store.jobs] == [1, 4, 5, 6]


def test_retry_respects_the_services_retry_after(store, storage):
    document = store.add_document(storage)
    job = extraction.enqueue(FakeDb(), document.id)
    before = datetime.now(UTC)

    extraction.fail(FakeDb(), job, "provider_unavailable", True, retry_after=60)

    assert store.jobs[-1].run_after - before >= timedelta(seconds=60)


def test_permanent_failure_is_not_retried(store, storage):
    document = store.add_document(storage)
    job = extraction.enqueue(FakeDb(), document.id)

    assert extraction.fail(FakeDb(), job, "unreadable_document", False, None) is False
    assert len(store.jobs) == 1


# Confirming values


def test_confirm_marks_unchanged_values_confirmed_and_changed_ones_corrected(store, storage):
    document = store.add_document(storage)
    extraction.save_result(FakeDb(), document.id, {"full_name": "Иван", "course": 2}, {})
    student = uuid.uuid4()

    extraction.confirm(FakeDb(), document.id, {"full_name": "Иван", "course": "3", "specialty": "КСТ"}, student)

    states = {f.field_name: (f.state, f.confirmed_value) for f in store.fields}
    assert states == {
        "full_name": (FieldState.CONFIRMED, "Иван"),
        "course": (FieldState.CORRECTED, "3"),
        "specialty": (FieldState.CORRECTED, "КСТ"),  # typed by hand: nothing was extracted
    }
    assert not extraction.all_confirmed(store.fields, ("full_name", "faculty_number"))
    assert extraction.all_confirmed(store.fields, ("full_name", "course", "specialty"))


# The worker


def test_worker_stores_a_completed_result(store, storage):
    document = store.add_document(storage)
    extraction.enqueue(FakeDb(), document.id)
    calls = []

    ocr = ocr_returning(200, certificate_result(document), calls)
    assert worker.run_once(FakeDb(), storage, ocr, NO_LETTERS)

    assert document.processing_status == ProcessingStatus.SUCCEEDED
    assert store.jobs[0].status == JobStatus.SUCCEEDED
    assert {f.field_name: f.extracted_value for f in store.fields} == {
        "full_name": "Иван Петров", "faculty_number": "121220045", "specialty": "КСТ", "course": "2",
    }
    assert len(calls) == 1
    assert not worker.run_once(FakeDb(), storage, ocr_returning(200, {}), NO_LETTERS)  # nothing left to do


def test_worker_keeps_issues_of_a_partial_result(store, storage):
    document = store.add_document(storage)
    extraction.enqueue(FakeDb(), document.id)

    ocr = ocr_returning(200, certificate_result(document, partial=True))
    worker.run_once(FakeDb(), storage, ocr, NO_LETTERS)

    specialty = next(f for f in store.fields if f.field_name == "specialty")
    assert document.processing_status == ProcessingStatus.PARTIAL
    assert (specialty.extracted_value, specialty.issue_codes) == (None, ["missing"])


def test_worker_flags_a_different_kind_of_document(store, storage):
    document = store.add_document(storage)
    extraction.enqueue(FakeDb(), document.id)
    answer = certificate_result(document) | {"detectedDocumentType": "placement_order"}

    worker.run_once(FakeDb(), storage, ocr_returning(200, answer), NO_LETTERS)

    assert document.processing_status == ProcessingStatus.PARTIAL
    assert extraction.last_warning(FakeDb(), document.id) == "document_type_mismatch"


def test_worker_schedules_a_retry_when_the_service_is_down(store, storage):
    document = store.add_document(storage)
    extraction.enqueue(FakeDb(), document.id)

    worker.run_once(FakeDb(), storage, ocr_error("provider_unavailable", retryable=True), NO_LETTERS)

    assert [(j.attempt_no, j.status) for j in store.jobs] == [(1, JobStatus.FAILED), (2, JobStatus.PENDING)]
    assert document.processing_status == ProcessingStatus.PENDING


def test_worker_gives_up_on_a_permanent_error(store, storage):
    document = store.add_document(storage)
    extraction.enqueue(FakeDb(), document.id)

    ocr = ocr_error("unreadable_document", retryable=False, status_code=422)
    worker.run_once(FakeDb(), storage, ocr, NO_LETTERS)

    assert document.processing_status == ProcessingStatus.FAILED
    assert extraction.last_error(FakeDb(), document.id) == "unreadable_document"
    assert len(store.jobs) == 1


def test_worker_fails_the_attempt_on_an_unexpected_ocr_answer(store, storage):
    document = store.add_document(storage)
    extraction.enqueue(FakeDb(), document.id)

    worker.run_once(FakeDb(), storage, ocr_returning(200, {"documentId": "only this"}), NO_LETTERS)

    assert document.processing_status == ProcessingStatus.FAILED
    assert extraction.last_error(FakeDb(), document.id) == "unexpected_error"


def test_worker_ignores_the_result_of_a_job_given_up_on_meanwhile(store, storage):
    document = store.add_document(storage)
    job = extraction.enqueue(FakeDb(), document.id)

    def handler(request):
        job.status = JobStatus.FAILED  # stuck-job recovery by another worker
        return httpx.Response(200, json=certificate_result(document))

    ocr = OcrClient("http://ocr", "t", 5, transport=httpx.MockTransport(handler))
    worker.run_once(FakeDb(), storage, ocr, NO_LETTERS)

    assert store.fields == [] and job.status == JobStatus.FAILED


def test_worker_ignores_the_result_for_a_document_deleted_meanwhile(store, storage):
    document = store.add_document(storage)
    extraction.enqueue(FakeDb(), document.id)

    def handler(request):
        store.delete_for_document(None, document.id)
        del store.documents[document.id]
        return httpx.Response(200, json=certificate_result(document))

    ocr = OcrClient("http://ocr", "t", 5, transport=httpx.MockTransport(handler))
    worker.run_once(FakeDb(), storage, ocr, NO_LETTERS)

    assert store.fields == [] and store.jobs == []


def test_worker_stores_a_letter_evaluation(store, storage):
    document = store.add_document(storage, doc_type="motivational_letter")
    extraction.enqueue(FakeDb(), document.id, JobKind.LETTER_EVALUATION)

    worker.run_once(FakeDb(), storage, ocr_returning(500, {}), letters_returning(200, LETTER_RESULT))

    evaluation = store.evaluations[document.id]
    assert document.processing_status == ProcessingStatus.SUCCEEDED
    assert (evaluation.overall_score, evaluation.eligibility_result) == (4.0, "manual_review")
    assert evaluation.scores["clarity"]["score"] == 4.0
    assert evaluation.eligibility["residence"]["status"] == "met"


def test_letter_evaluation_retries_keep_their_kind(store, storage):
    document = store.add_document(storage, doc_type="motivational_letter")
    extraction.enqueue(FakeDb(), document.id, JobKind.LETTER_EVALUATION)

    letters = letters_returning(504, {"error": {"code": "provider_timeout", "message": "-", "retryable": True}})
    worker.run_once(FakeDb(), storage, ocr_returning(500, {}), letters)

    assert [(j.kind, j.status) for j in store.jobs] == [
        (JobKind.LETTER_EVALUATION, JobStatus.FAILED), (JobKind.LETTER_EVALUATION, JobStatus.PENDING)]
    assert document.processing_status == ProcessingStatus.PENDING


@pytest.mark.parametrize("code", ["provider_rejected", "no_text"])
def test_letter_evaluation_is_not_retried_when_it_cannot_succeed(store, storage, code):
    document = store.add_document(storage, doc_type="motivational_letter")
    extraction.enqueue(FakeDb(), document.id, JobKind.LETTER_EVALUATION)

    letters = letters_returning(502, {"error": {"code": code, "message": "-", "retryable": False}})
    worker.run_once(FakeDb(), storage, ocr_returning(500, {}), letters)

    assert [(j.status, j.error_code) for j in store.jobs] == [(JobStatus.FAILED, code)]
    assert document.processing_status == ProcessingStatus.FAILED


def test_evaluation_rows_follow_the_services_order():
    stored = {"completeness": 1, "unknown": 2, "clarity": 3, "motivation": 4}

    ordered = documents_service._ordered(stored, ("clarity", "motivation", "necessity", "completeness"))

    assert list(ordered) == ["clarity", "motivation", "completeness", "unknown"]


def test_stuck_job_is_tried_again(store, storage):
    document = store.add_document(storage)
    job = extraction.enqueue(FakeDb(), document.id)
    job.status = JobStatus.PROCESSING
    job.started_at = datetime.now(UTC) - timedelta(minutes=5)

    worker.recover_stuck_jobs(FakeDb())

    assert [(j.attempt_no, j.status, j.error_code) for j in store.jobs] == [
        (1, JobStatus.FAILED, "worker_stopped"), (2, JobStatus.PENDING, None)]


# The submission check (the real confirmed_document_types)


def confirmed(store, document, values: dict[str, str]) -> None:
    extraction.confirm(FakeDb(), document.id, values, uuid.uuid4())
    document.processing_status = ProcessingStatus.PARTIAL


ALL_VALUES = {"full_name": "Иван", "faculty_number": "121220045", "specialty": "КСТ", "course": "2"}


def test_submission_needs_every_field_confirmed(store, storage):
    half = store.add_document(storage)
    confirmed(store, half, {"full_name": "Иван"})
    complete = store.add_document(storage)
    confirmed(store, complete, ALL_VALUES)

    assert documents_service.confirmed_document_types(FakeDb(), half.application_id) == set()
    assert documents_service.confirmed_document_types(FakeDb(), complete.application_id) == {
        "student_status_certificate"}


def test_document_to_replace_or_being_read_again_does_not_count(store, storage):
    replaced = store.add_document(storage)
    confirmed(store, replaced, ALL_VALUES)
    replaced.review_status = "needs_replacement"
    rereading = store.add_document(storage)
    confirmed(store, rereading, ALL_VALUES)
    rereading.processing_status = ProcessingStatus.PENDING  # "Read again" pressed

    for document in (replaced, rereading):
        assert documents_service.confirmed_document_types(FakeDb(), document.application_id) == set()
