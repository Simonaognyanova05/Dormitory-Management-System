import type { ApplicationStatus, DocumentType, ProcessingStatus, Role } from "./api/types";

export const STATUS_LABELS: Record<ApplicationStatus, string> = {
  draft: "Draft",
  submitted: "Submitted",
  under_review: "Under review",
  needs_correction: "Needs correction",
  approved: "Approved",
  rejected: "Rejected",
};

export const STATUS_COLORS: Record<ApplicationStatus, string> = {
  draft: "gray",
  submitted: "blue",
  under_review: "indigo",
  needs_correction: "orange",
  approved: "green",
  rejected: "red",
};

/**
 * The admin's next steps, mirroring TRANSITIONS in monolith/app/modules/applications/service.py.
 * The server checks every change again, so this only decides which buttons to show.
 */
export const ADMIN_ACTIONS: Record<
  ApplicationStatus,
  { target: ApplicationStatus; label: string; color: string; needsReason: boolean }[]
> = {
  draft: [],
  submitted: [{ target: "under_review", label: "Take for review", color: "indigo", needsReason: false }],
  under_review: [
    { target: "approved", label: "Approve", color: "green", needsReason: false },
    { target: "needs_correction", label: "Return for correction", color: "orange", needsReason: true },
    { target: "rejected", label: "Reject", color: "red", needsReason: true },
  ],
  needs_correction: [],
  approved: [],
  rejected: [],
};

export const ROLE_LABELS: Record<Role, string> = { student: "Student", admin: "Administrator" };

export const FIELD_LABELS: Record<string, string> = {
  full_name: "Full name",
  email: "Email",
  password: "Password",
  phone: "Phone",
  faculty_number: "Faculty number",
  specialty: "Specialty",
  course: "Course",
  permanent_address: "Permanent address",
  student_status_certificate: "Student status certificate",
  order_number: "Order number",
  order_date: "Order date",
  dormitory: "Dormitory",
  room: "Room",
  city: "City",
  address_line: "Address",
};

export const DOCUMENT_TYPE_LABELS: Record<DocumentType, string> = {
  student_status_certificate: "Student status certificate",
  placement_order: "Placement order",
  placement_form: "Placement form",
  address_registration: "Address registration",
  medical: "Medical document",
  motivational_letter: "Motivational letter",
};

/** Types the OCR service reads, mirroring EXTRACTION in monolith/app/modules/documents/types.py. */
/** Read automatically on upload: by OCR, or for the letter by the AI evaluation service. */
export const AUTO_READ_TYPES: DocumentType[] = ["student_status_certificate", "placement_order", "motivational_letter"];

/** Read by OCR only when the student asks (FR-17, FR-18), mirroring Extraction.ON_REQUEST. */
export const ON_REQUEST_TYPES: DocumentType[] = ["placement_form", "address_registration"];

export const ELIGIBILITY_LABELS: Record<string, { label: string; color: string }> = {
  all_conditions_indicated_as_met: { label: "All conditions met, according to the letter", color: "green" },
  not_eligible_according_to_letter: { label: "Not eligible, according to the letter", color: "red" },
  manual_review: { label: "Needs manual review", color: "orange" },
  met: { label: "Met", color: "green" },
  not_met: { label: "Not met", color: "red" },
  unknown: { label: "Unknown", color: "gray" },
};

export const PROCESSING_LABELS: Record<ProcessingStatus, { label: string; color: string }> = {
  not_applicable: { label: "Stored", color: "gray" },
  not_started: { label: "Not read yet", color: "gray" },
  pending: { label: "Waiting to be read", color: "blue" },
  processing: { label: "Reading…", color: "blue" },
  succeeded: { label: "Read", color: "green" },
  partial: { label: "Read, check the values", color: "orange" },
  failed: { label: "Could not be read", color: "red" },
};

export const ISSUE_LABELS: Record<string, string> = {
  missing: "Not found in the document",
  invalid_format: "Looks wrong",
  uncertain: "Not sure",
};

export function formatDate(value: string | null): string {
  if (!value) return "—";
  return new Date(value).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

/**
 * Why automatic reading failed, by the error code of the last attempt (OCR and AI evaluation services).
 * Students get a reason only when the problem is the file itself; then "Read again" is hidden.
 */
export const EXTRACTION_ERRORS: Record<string, { admin: string; student?: string }> = {
  no_text: {
    admin: "The letter has no selectable text: it looks scanned.",
    student: "The letter has no selectable text: it looks scanned. Delete it and upload a PDF saved from a text editor.",
  },
  unreadable_document: {
    admin: "The scan is unreadable.",
    student: "The scan is unreadable. Upload a sharper copy, or enter the values by hand.",
  },
  ...Object.fromEntries(
    ["not_pdf", "invalid_pdf", "unsupported_file", "unsupported_media_type"].map((code) => [
      code,
      { admin: "The file is not a readable PDF or image.", student: "The file cannot be opened. Upload it again as a PDF." },
    ]),
  ),
  ...Object.fromEntries(
    ["file_too_large", "payload_too_large", "page_limit_exceeded", "too_many_pages"].map((code) => [
      code,
      { admin: "The file is too large or has too many pages.", student: "The file is too large or has too many pages. Upload a shorter one." },
    ]),
  ),
  provider_rejected: { admin: "The AI provider rejected the request: check the API key and credits." },
  provider_request_rejected: { admin: "The AI provider rejected the request: check the API key and credits." },
  provider_configuration_error: { admin: "The service is not configured: check its AI provider key." },
  service_not_configured: { admin: "The service is not configured: check its API key and service token." },
  processing_not_configured: { admin: "The service is not configured: check its AI provider settings." },
  unauthorized: { admin: "The service token in the monolith does not match the service's." },
  provider_unavailable: { admin: "The AI provider was unavailable after 3 attempts." },
  provider_timeout: { admin: "The AI provider did not answer in time, 3 times." },
  processing_timeout: { admin: "Processing timed out, 3 times." },
  unreachable: { admin: "The service could not be reached after 3 attempts: is it running?" },
  timeout: { admin: "The service did not answer in time, 3 times." },
  provider_bad_response: { admin: "The AI provider's answer could not be read." },
  file_missing: { admin: "The stored file is missing." },
  worker_stopped: { admin: "The worker stopped while processing, 3 times." },
};
