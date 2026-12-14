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
