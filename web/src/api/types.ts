// Shapes of the monolith's JSON, as defined in monolith/app/modules/*/schemas.py.

export type Role = "student" | "admin";

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: Role;
}

export interface SessionInfo {
  user: User;
  csrf_token: string;
}

export const APPLICATION_STATUSES = [
  "draft",
  "submitted",
  "under_review",
  "needs_correction",
  "approved",
  "rejected",
] as const;

export type ApplicationStatus = (typeof APPLICATION_STATUSES)[number];

export interface ApplicantData {
  full_name: string;
  email: string;
  phone: string | null;
  faculty_number: string | null;
  specialty: string | null;
  course: number | null;
  permanent_address: string | null;
}

export interface StatusHistoryEntry {
  from_status: ApplicationStatus | null;
  to_status: ApplicationStatus;
  changed_by: string;
  reason: string | null;
  changed_at: string;
}

export interface ApplicationDetail {
  id: string;
  student_id: string;
  status: ApplicationStatus;
  submitted_at: string | null;
  admin_note: string | null;
  decision_reason: string | null;
  created_at: string;
  updated_at: string;
  editable: boolean;
  applicant: ApplicantData;
  history: StatusHistoryEntry[];
}

export interface ApplicationSummary {
  id: string;
  status: ApplicationStatus;
  student: { id: string; full_name: string; email: string };
  submitted_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface Notification {
  id: string;
  application_id: string | null;
  message: string; // English
  status: string | null;
  reason: string | null;
  created_at: string;
  read_at: string | null;
}

export interface NotificationPage extends Page<Notification> {
  unread: number;
}

export interface Page<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
}

/** Fields a student may change (ApplicationUpdate). Only the keys sent are changed. */
export interface ApplicationUpdate {
  full_name?: string;
  phone?: string | null;
  faculty_number?: string | null;
  specialty?: string | null;
  course?: number | null;
  permanent_address?: string | null;
}

export interface MissingItem {
  kind: "field" | "document";
  name: string;
  message: string;
}

export interface FieldError {
  field: string;
  code?: string;
  message: string;
  params?: Record<string, string | number>;
}

export type DocumentType =
  | "student_status_certificate"
  | "placement_order"
  | "placement_form"
  | "address_registration"
  | "medical"
  | "motivational_letter";

export type ProcessingStatus =
  | "not_applicable"
  | "not_started"
  | "pending"
  | "processing"
  | "succeeded"
  | "partial"
  | "failed";

export interface DocumentInfo {
  id: string;
  application_id: string;
  doc_type: DocumentType;
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  uploaded_at: string;
  review_status: "pending" | "accepted" | "needs_replacement";
  processing_status: ProcessingStatus;
  extraction_error: string | null;
  extraction_warning: string | null;
  fields_confirmed: boolean;
}

export interface DocumentField {
  name: string;
  extracted_value: string | null;
  confirmed_value: string | null;
  state: "extracted" | "corrected" | "confirmed" | null;
  issues: ("missing" | "invalid_format" | "uncertain")[];
}

export interface LetterEvaluation {
  overall_score: number;
  eligibility_result: "not_eligible_according_to_letter" | "all_conditions_indicated_as_met" | "manual_review";
  scores: Record<string, { criterion: string; score: number }>;
  eligibility: Record<string, { requirement: string; status: "met" | "not_met" | "unknown"; description: string }>;
  created_at: string;
}

export interface Occupancy {
  capacity: number;
  occupied: number;
  free: number;
}

export interface Room extends Occupancy {
  id: string;
  number: string;
}

export interface DormitorySummary extends Occupancy {
  id: string;
  name: string;
  address: string | null;
  rooms: number;
}

export interface DormitoryDetail extends DormitorySummary {
  room_list: Room[];
}

export interface ApplicationsByStatus {
  created_from: string | null;
  created_to: string | null;
  total: number;
  statuses: { status: ApplicationStatus; count: number }[];
}

export interface OccupancyReport {
  totals: Occupancy;
  dormitories: DormitorySummary[];
}

export interface Placement {
  id: string;
  application_id: string;
  student_id: string;
  student_name: string;
  dormitory_id: string;
  dormitory_name: string;
  room_id: string;
  room_number: string;
  start_date: string;
  end_date: string | null;
  status: "active" | "ended";
}
