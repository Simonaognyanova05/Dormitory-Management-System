/** What the screens need besides text (which is in i18n/): colors, and which actions and documents go where. */
import type { ApplicationStatus, DocumentType, ProcessingStatus } from "./api/types";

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
export const ADMIN_ACTIONS: Record<ApplicationStatus, { target: ApplicationStatus; color: string; needsReason: boolean }[]> = {
  draft: [],
  submitted: [{ target: "under_review", color: "indigo", needsReason: false }],
  under_review: [
    { target: "approved", color: "green", needsReason: false },
    { target: "needs_correction", color: "orange", needsReason: true },
    { target: "rejected", color: "red", needsReason: true },
  ],
  needs_correction: [],
  approved: [],
  rejected: [],
};

/** Read automatically on upload: by OCR, or for the letter by the AI evaluation service. */
export const AUTO_READ_TYPES: DocumentType[] = ["student_status_certificate", "placement_order", "motivational_letter"];

/** Read by OCR only when the student asks (FR-17, FR-18), mirroring Extraction.ON_REQUEST. */
export const ON_REQUEST_TYPES: DocumentType[] = ["placement_form", "address_registration"];

export const ELIGIBILITY_COLORS: Record<string, string> = {
  all_conditions_indicated_as_met: "green",
  not_eligible_according_to_letter: "red",
  manual_review: "orange",
  met: "green",
  not_met: "red",
  unknown: "gray",
};

export const PROCESSING_COLORS: Record<ProcessingStatus, string> = {
  not_applicable: "gray",
  not_started: "gray",
  pending: "blue",
  processing: "blue",
  succeeded: "green",
  partial: "orange",
  failed: "red",
};
