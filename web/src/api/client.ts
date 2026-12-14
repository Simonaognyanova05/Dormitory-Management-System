import type {
  ApplicationDetail,
  DocumentField,
  DocumentInfo,
  DocumentType,
  DormitoryDetail,
  DormitorySummary,
  Placement,
  Room,
  ApplicationStatus,
  ApplicationsByStatus,
  ApplicationSummary,
  ApplicationUpdate,
  FieldError,
  LetterEvaluation,
  MissingItem,
  NotificationPage,
  OccupancyReport,
  Page,
  SessionInfo,
  User,
} from "./types";

/** An error answer of the API: {"error": {"code", "message", "details"}}. */
export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details: Record<string, unknown> = {},
  ) {
    super(message);
  }

  /** Per-field problems of a 422 validation_error. */
  get fields(): FieldError[] {
    return Array.isArray(this.details.fields) ? (this.details.fields as FieldError[]) : [];
  }

  /** What is missing before submitting (422 incomplete_application). */
  get missing(): MissingItem[] {
    return Array.isArray(this.details.missing) ? (this.details.missing as MissingItem[]) : [];
  }
}

// The CSRF token comes with login and /me. Every request that changes data sends it back.
let csrfToken = "";
let onUnauthorized = () => {};
let onSessionChanged = () => {};

export function setCsrfToken(token: string) {
  csrfToken = token;
}

/** Called when the session has expired or ended on the server. */
export function setUnauthorizedHandler(handler: () => void) {
  onUnauthorized = handler;
}

/** Called when the CSRF token no longer matches, e.g. after a login in another tab. */
export function setSessionChangedHandler(handler: () => void) {
  onSessionChanged = handler;
}

const UNSAFE = new Set(["POST", "PUT", "PATCH", "DELETE"]);

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  const isForm = body instanceof FormData; // the browser sets the multipart Content-Type itself
  if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";
  if (UNSAFE.has(method) && csrfToken) headers["X-CSRFToken"] = csrfToken;

  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers,
      credentials: "same-origin",
      body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "network_error", "Cannot reach the server. Check your connection.");
  }

  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith("/auth/")) onUnauthorized();
    const error = data?.error;
    if (response.status === 403 && error?.code === "csrf_failed") onSessionChanged();
    throw new ApiError(
      response.status,
      error?.code ?? "http_error",
      error?.message ?? `The server answered ${response.status}.`,
      error?.details ?? {},
    );
  }
  return data as T;
}

function query(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export const api = {
  register: (email: string, password: string, full_name: string) =>
    request<User>("POST", "/auth/register", { email, password, full_name }),
  login: (email: string, password: string) =>
    request<SessionInfo>("POST", "/auth/login", { email, password }),
  logout: () => request<void>("POST", "/auth/logout"),
  me: () => request<SessionInfo>("GET", "/auth/me"),

  listApplications: (params: {
    status?: ApplicationStatus;
    q?: string;
    page?: number;
    page_size?: number;
  }) => request<Page<ApplicationSummary>>("GET", `/applications${query(params)}`),
  getApplication: (id: string) => request<ApplicationDetail>("GET", `/applications/${id}`),
  createApplication: () => request<ApplicationDetail>("POST", "/applications"),
  updateApplication: (id: string, changes: ApplicationUpdate) =>
    request<ApplicationDetail>("PATCH", `/applications/${id}`, changes),
  submitApplication: (id: string) =>
    request<ApplicationDetail>("POST", `/applications/${id}/submit`),
  changeStatus: (id: string, target_status: ApplicationStatus, reason?: string) =>
    request<ApplicationDetail>("POST", `/applications/${id}/status`, {
      target_status,
      reason: reason || null,
    }),

  listDocuments: (applicationId: string) =>
    request<DocumentInfo[]>("GET", `/applications/${applicationId}/documents`),
  uploadDocument: (applicationId: string, docType: DocumentType, file: File) => {
    const form = new FormData();
    form.append("doc_type", docType);
    form.append("file", file);
    return request<DocumentInfo>("POST", `/applications/${applicationId}/documents`, form);
  },
  deleteDocument: (id: string) => request<void>("DELETE", `/documents/${id}`),
  startExtraction: (id: string) => request<DocumentInfo>("POST", `/documents/${id}/extraction`),
  getEvaluation: (id: string) => request<LetterEvaluation>("GET", `/documents/${id}/evaluation`),
  getFields: (id: string) => request<DocumentField[]>("GET", `/documents/${id}/fields`),
  confirmFields: (id: string, fields: { name: string; value: string }[]) =>
    request<DocumentField[]>("PUT", `/documents/${id}/fields`, { fields }),
  listDormitories: () => request<DormitorySummary[]>("GET", "/dormitories"),
  getDormitory: (id: string) => request<DormitoryDetail>("GET", `/dormitories/${id}`),
  createDormitory: (name: string, address: string) =>
    request<DormitoryDetail>("POST", "/dormitories", { name, address: address || null }),
  addRoom: (dormitoryId: string, number: string, capacity: number) =>
    request<Room>("POST", `/dormitories/${dormitoryId}/rooms`, { number, capacity }),
  updateRoom: (dormitoryId: string, roomId: string, changes: { number?: string; capacity?: number }) =>
    request<Room>("PATCH", `/dormitories/${dormitoryId}/rooms/${roomId}`, changes),

  listPlacements: (params: { dormitory_id?: string; application_id?: string; active_only?: boolean }) =>
    request<Placement[]>("GET", `/placements${query({ ...params, active_only: params.active_only ? "true" : undefined })}`),
  createPlacement: (application_id: string, room_id: string, start_date: string) =>
    request<Placement>("POST", "/placements", { application_id, room_id, start_date }),
  movePlacement: (id: string, room_id: string, date: string) =>
    request<Placement>("PATCH", `/placements/${id}`, { action: "move", room_id, date }),
  endPlacement: (id: string, end_date: string) =>
    request<Placement>("PATCH", `/placements/${id}`, { action: "end", end_date }),

  listNotifications: (params: { page?: number; page_size?: number }) =>
    request<NotificationPage>("GET", `/notifications${query(params)}`),
  markNotificationsRead: () => request<void>("POST", "/notifications/read"),

  applicationsByStatus: (params: { created_from?: string; created_to?: string }) =>
    request<ApplicationsByStatus>("GET", `/reports/applications-by-status${query(params)}`),
  occupancyReport: () => request<OccupancyReport>("GET", "/reports/occupancy"),

  /** Opened in a new tab: the session cookie goes along, the server checks access. */
  documentFileUrl: (id: string) => `/api/documents/${id}/file`,
};
