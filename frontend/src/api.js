// The only module that talks to the backend. Every call returns parsed JSON or throws ApiError
// carrying the server's own message.

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function describe(detail, fallback) {
  if (!detail) return fallback;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        const where = Array.isArray(item.loc) ? item.loc.filter((p) => p !== "body").join(" > ") : "";
        return where ? `${where}: ${item.msg}` : item.msg || JSON.stringify(item);
      })
      .join("; ");
  }
  return JSON.stringify(detail);
}

// Who to tell when the server says the login has ended (401) or that the password must be changed
// first. The auth provider sets these; a call that expects a 401 (the login form) passes
// `quiet: true`.
const handlers = { onUnauthorized: null, onPasswordChange: null };
export function setAuthHandlers(next) {
  handlers.onUnauthorized = next.onUnauthorized ?? null;
  handlers.onPasswordChange = next.onPasswordChange ?? null;
}

// The CSRF token is in a cookie the page may read; it goes back in a header on every change.
export function csrfToken() {
  const match = document.cookie.match(/(?:^|;\s*)cvere_csrf=([^;]*)/);
  return match ? decodeURIComponent(match[1]) : "";
}

// True when this browser holds a login cookie pair: the CSRF cookie is readable and is set at login
// and removed at logout, together with the session cookie. Without it nobody can be signed in, so
// there is no point asking the server who they are (and an anonymous visitor to a public page would
// otherwise get a 401 in the console for it).
export function hasSessionHint() {
  return csrfToken() !== "";
}

async function request(path, { method = "GET", json, body, quiet = false } = {}) {
  const init = { method, headers: {}, credentials: "same-origin" };
  if (method !== "GET") init.headers["X-CSRF-Token"] = csrfToken();
  if (json !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(json);
  } else if (body !== undefined) {
    init.body = body;
  }
  let response;
  try {
    response = await fetch(`/api${path}`, init);
  } catch {
    throw new ApiError("Could not reach the server. Check your connection and try again.", 0);
  }
  const text = await response.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }
  if (!response.ok) {
    if (response.status === 401 && !quiet) handlers.onUnauthorized?.();
    if (response.status === 403 && data?.detail === "password_change_required") {
      handlers.onPasswordChange?.();
    }
    throw new ApiError(
      describe(data && data.detail, `Request failed (${response.status})`),
      response.status
    );
  }
  return data;
}

// Like request(), but over XMLHttpRequest because fetch cannot report upload progress. Used for
// the CV upload only. `onProgress` receives a number from 0 to 100.
function upload(path, { body, onProgress }) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `/api${path}`);
    xhr.withCredentials = true;
    xhr.setRequestHeader("X-CSRF-Token", csrfToken());
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(Math.min(100, (event.loaded / event.total) * 100));
    };
    xhr.onerror = () =>
      reject(new ApiError("Could not reach the server. Check your connection and try again.", 0));
    xhr.onload = () => {
      let data = null;
      try {
        data = xhr.responseText ? JSON.parse(xhr.responseText) : null;
      } catch {
        data = null;
      }
      if (xhr.status >= 200 && xhr.status < 300) return resolve(data);
      if (xhr.status === 401) handlers.onUnauthorized?.();
      reject(new ApiError(describe(data && data.detail, `Request failed (${xhr.status})`), xhr.status));
    };
    xhr.send(body);
  });
}

function query(params) {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") search.set(key, value);
  });
  const text = search.toString();
  return text ? `?${text}` : "";
}

export const api = {
  // accounts
  login: (email, password) =>
    request("/auth/login", { method: "POST", json: { email, password }, quiet: true }),
  logout: () => request("/auth/logout", { method: "POST", quiet: true }),
  me: () => request("/auth/me", { quiet: true }),
  changePassword: (currentPassword, newPassword) =>
    request("/auth/change-password", {
      method: "POST",
      json: { current_password: currentPassword, new_password: newPassword },
    }),
  users: () => request("/users"),
  createUser: (user) => request("/users", { method: "POST", json: user }),
  deactivateUser: (id) => request(`/users/${id}/deactivate`, { method: "POST" }),
  reactivateUser: (id) => request(`/users/${id}/reactivate`, { method: "POST" }),
  changeRole: (id, role) => request(`/users/${id}/role`, { method: "PUT", json: { role } }),
  resetPassword: (id) => request(`/users/${id}/reset-password`, { method: "POST" }),

  // public
  publicJobs: () => request("/public/jobs"),
  publicJob: (id) => request(`/public/jobs/${id}`),
  applicationStatus: (token) =>
    request(`/public/applications/status/${encodeURIComponent(token)}`),
  candidateSlots: (token, invitationId) =>
    request(
      `/public/applications/status/${encodeURIComponent(token)}/slots?invitation_id=${invitationId}`
    ),
  book: (token, invitationId, slotId) =>
    request(`/public/applications/status/${encodeURIComponent(token)}/bookings`, {
      method: "POST",
      json: { invitation_id: invitationId, slot_id: slotId },
    }),
  candidateReschedule: (token, bookingId, slotId) =>
    request(
      `/public/applications/status/${encodeURIComponent(token)}/bookings/${bookingId}/reschedule`,
      { method: "POST", json: { slot_id: slotId } }
    ),
  candidateCancel: (token, bookingId) =>
    request(`/public/applications/status/${encodeURIComponent(token)}/bookings/${bookingId}/cancel`, {
      method: "POST",
    }),
  candidateIcsUrl: (token, bookingId) =>
    `/api/public/applications/status/${encodeURIComponent(token)}/bookings/${bookingId}/ics`,
  acceptOffer: (token) =>
    request(`/public/applications/status/${encodeURIComponent(token)}/offer/accept`, { method: "POST" }),
  declineOffer: (token, reason) =>
    request(`/public/applications/status/${encodeURIComponent(token)}/offer/decline`, {
      method: "POST",
      json: reason ? { reason } : {},
    }),
  demographics: (token) =>
    request(`/public/applications/status/${encodeURIComponent(token)}/demographics`),
  saveDemographics: (token, answers) =>
    request(`/public/applications/status/${encodeURIComponent(token)}/demographics`, {
      method: "POST",
      json: answers,
    }),
  deleteDemographics: (token) =>
    request(`/public/applications/status/${encodeURIComponent(token)}/demographics`, {
      method: "DELETE",
    }),
  // the candidate's data rights; both are confirmed on the page and sent with confirm: true
  exportMyData: (token) =>
    request(`/public/applications/status/${encodeURIComponent(token)}/export`, {
      method: "POST",
      json: { confirm: true },
    }),
  deleteMyApplication: (token) =>
    request(`/public/applications/status/${encodeURIComponent(token)}/delete`, {
      method: "POST",
      json: { confirm: true },
    }),
  requestReview: (token, message) =>
    request(`/public/applications/status/${encodeURIComponent(token)}/review`, {
      method: "POST",
      json: message ? { message } : {},
    }),
  // With `onProgress` the CV is sent over XMLHttpRequest so the page can show upload progress.
  apply: (jobId, formData, onProgress) =>
    onProgress
      ? upload(`/jobs/${jobId}/applications`, { body: formData, onProgress })
      : request(`/jobs/${jobId}/applications`, { method: "POST", body: formData }),

  // recruiter
  jobs: () => request("/jobs"),
  job: (id) => request(`/jobs/${id}`),
  createJob: (job) => request("/jobs", { method: "POST", json: job }),
  updateJob: (id, job) => request(`/jobs/${id}`, { method: "PUT", json: job }),
  publishJob: (id) => request(`/jobs/${id}/publish`, { method: "POST" }),
  closeJob: (id) => request(`/jobs/${id}/close`, { method: "POST" }),
  queue: () => request("/jobs/queue"),
  jobApplications: (id) => request(`/jobs/${id}/applications`),
  reparse: (applicationId) =>
    request(`/applications/${applicationId}/reparse`, { method: "POST" }),

  application: (id) => request(`/applications/${id}`),
  assessment: (id) => request(`/applications/${id}/assessment`),
  assess: (id) => request(`/applications/${id}/assess`, { method: "POST" }),
  verification: (id) => request(`/applications/${id}/verification`),
  verify: (id) => request(`/applications/${id}/verify`, { method: "POST" }),
  revealIdentity: (id) => request(`/applications/${id}/identity`, { method: "POST" }),

  ranking: (jobId, reveal = false) =>
    request(`/jobs/${jobId}/ranking${reveal ? "?reveal=true" : ""}`),
  refreshRanking: (jobId) => request(`/jobs/${jobId}/ranking/refresh`, { method: "POST" }),
  bulkDecision: (jobId, applicationIds, decision, reason) =>
    request(`/jobs/${jobId}/shortlist/bulk`, {
      method: "POST",
      json: { application_ids: applicationIds, decision, ...(reason ? { reason } : {}) },
    }),
  // One application: decision is shortlist | reject | undo | undo_reject.
  decide: (applicationId, decision, reason) =>
    request(`/applications/${applicationId}/${decision.replace("_", "-")}`, {
      method: "POST",
      json: reason ? { reason } : {},
    }),
  compare: (jobId, ids, reveal = false) =>
    request(`/jobs/${jobId}/compare?ids=${ids.join(",")}${reveal ? "&reveal=true" : ""}`),

  rubrics: (jobId) => request(`/jobs/${jobId}/rubrics`),
  rubric: (jobId, version) =>
    request(`/jobs/${jobId}/rubric${version ? `?version=${version}` : ""}`),
  generateRubric: (jobId) => request(`/jobs/${jobId}/rubric/generate`, { method: "POST" }),
  saveRubric: (rubricId, payload) =>
    request(`/rubrics/${rubricId}`, { method: "PUT", json: payload }),
  approveRubric: (rubricId) => request(`/rubrics/${rubricId}/approve`, { method: "POST" }),
  reviseRubric: (rubricId) => request(`/rubrics/${rubricId}/revise`, { method: "POST" }),

  // interviews
  jobInterviewers: (jobId) => request(`/jobs/${jobId}/interviewers`),
  assignInterviewer: (jobId, userId) =>
    request(`/jobs/${jobId}/interviewers`, { method: "POST", json: { user_id: userId } }),
  removeInterviewer: (jobId, userId) =>
    request(`/jobs/${jobId}/interviewers/${userId}`, { method: "DELETE" }),
  interviewPlan: (jobId) => request(`/jobs/${jobId}/interview-stages`),
  createStage: (jobId, stage) =>
    request(`/jobs/${jobId}/interview-stages`, { method: "POST", json: stage }),
  updateStage: (stageId, stage) =>
    request(`/interview-stages/${stageId}`, { method: "PUT", json: stage }),
  deleteStage: (stageId) => request(`/interview-stages/${stageId}`, { method: "DELETE" }),
  applicationInterviews: (applicationId) => request(`/applications/${applicationId}/interviews`),
  invite: (applicationId, stageId) =>
    request(`/applications/${applicationId}/interview-invitations`, {
      method: "POST",
      json: { stage_id: stageId },
    }),
  invitationMessage: (invitationId) =>
    request(`/interview-invitations/${invitationId}/message`, { method: "POST" }),
  kit: (kitId) => request(`/interview-kits/${kitId}`),
  regenerateKit: (applicationId, stageId) =>
    request(`/applications/${applicationId}/interview-kits/${stageId}/regenerate`, { method: "POST" }),
  saveKit: (kitId, dimensions) =>
    request(`/interview-kits/${kitId}`, { method: "PUT", json: { dimensions } }),
  slots: (filters = {}) => request(`/interview-slots${query(filters)}`),
  publishSlots: (slot) => request("/interview-slots", { method: "POST", json: slot }),
  deleteSlot: (slotId) => request(`/interview-slots/${slotId}`, { method: "DELETE" }),
  cancelBooking: (bookingId, reason) =>
    request(`/interview-bookings/${bookingId}/cancel`, { method: "POST", json: { reason } }),
  rescheduleBooking: (bookingId, slotId, reason) =>
    request(`/interview-bookings/${bookingId}/reschedule`, {
      method: "POST",
      json: { slot_id: slotId, reason },
    }),
  bookingIcsUrl: (bookingId) => `/api/interview-bookings/${bookingId}/ics`,
  interview: (bookingId) => request(`/interview-bookings/${bookingId}`),
  saveScorecard: (bookingId, scorecard) =>
    request(`/interview-bookings/${bookingId}/scorecard`, { method: "PUT", json: scorecard }),
  submitScorecard: (bookingId, { confirm = false, kitId } = {}) =>
    request(`/interview-bookings/${bookingId}/scorecard/submit`, {
      method: "POST",
      json: { confirm, ...(kitId ? { kit_id: kitId } : {}) },
    }),
  bookingScorecards: (bookingId) => request(`/interview-bookings/${bookingId}/scorecards`),
  unlockScorecard: (scorecardId, reason) =>
    request(`/scorecards/${scorecardId}/unlock`, { method: "POST", json: { reason } }),
  interviewResults: (applicationId) => request(`/applications/${applicationId}/interview-results`),
  myInterviews: () => request("/my-interviews"),

  // decisions, offers, feedback and reviews (M8)
  decisionPacket: (applicationId) => request(`/applications/${applicationId}/decision-packet`),
  makeDecision: (applicationId, { outcome, reason, confirmAgainstPanel = false }) =>
    request(`/applications/${applicationId}/decisions`, {
      method: "POST",
      json: { outcome, reason, confirm_against_panel: confirmAgainstPanel },
    }),
  releaseHold: (applicationId, note = "") =>
    request(`/applications/${applicationId}/release-hold`, { method: "POST", json: { note } }),
  pendingDecisions: () => request("/decisions/pending"),
  approveDecision: (decisionId, note = "") =>
    request(`/decisions/${decisionId}/approve`, { method: "POST", json: { note } }),
  returnDecision: (decisionId, note) =>
    request(`/decisions/${decisionId}/return`, { method: "POST", json: { note } }),
  offer: (applicationId) => request(`/applications/${applicationId}/offer`),
  sendOffer: (applicationId, details) =>
    request(`/applications/${applicationId}/offer`, { method: "POST", json: details }),
  // The preview is a PDF: returns an object URL the page can open.
  async previewOffer(applicationId, details) {
    let response;
    try {
      response = await fetch(`/api/applications/${applicationId}/offer/preview`, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken() },
        body: JSON.stringify(details),
      });
    } catch {
      throw new ApiError("Could not reach the server. Check your connection and try again.", 0);
    }
    if (!response.ok) {
      let detail = null;
      try {
        detail = (await response.json()).detail;
      } catch {
        // not JSON
      }
      throw new ApiError(describe(detail, `The preview failed (${response.status})`), response.status);
    }
    return URL.createObjectURL(await response.blob());
  },
  offerLetterUrl: (offerId) => `/api/offers/${offerId}/letter`,
  offerMessage: (offerId) => request(`/offers/${offerId}/message`, { method: "POST" }),
  withdrawOffer: (offerId, reason) =>
    request(`/offers/${offerId}/withdraw`, { method: "POST", json: { reason } }),
  feedback: (applicationId) => request(`/applications/${applicationId}/feedback`),
  prepareFeedback: (applicationId) =>
    request(`/applications/${applicationId}/feedback`, { method: "POST" }),
  saveFeedback: (applicationId, strengths, development) =>
    request(`/applications/${applicationId}/feedback`, {
      method: "PUT",
      json: { strengths, development },
    }),
  approveFeedback: (applicationId) =>
    request(`/applications/${applicationId}/feedback/approve`, { method: "POST" }),
  fairnessSummary: () => request("/fairness/summary"),
  retention: () => request("/retention"),
  retentionPreview: () => request("/retention/preview"),
  runRetentionSweep: (dryRun = false) =>
    request("/retention/run", { method: "POST", json: { dry_run: dryRun } }),
  archiveApplication: (applicationId) =>
    request(`/retention/applications/${applicationId}/archive`, {
      method: "POST",
      json: { confirm: true },
    }),
  fairnessReport: (jobId) => request(`/fairness/jobs/${jobId}`),
  reviewRequests: (status = "open") => request(`/review-requests?status=${status}`),
  resolveReview: (reviewId, outcome, response) =>
    request(`/review-requests/${reviewId}/resolve`, { method: "POST", json: { outcome, response } }),

  // workspace
  dashboard: () => request("/dashboard"),
  retryJob: (jobId) => request(`/jobs/queue/${jobId}/retry`, { method: "POST" }),
  board: (jobId) => request(`/jobs/${jobId}/board`),
  timeline: (applicationId) => request(`/applications/${applicationId}/timeline`),
  cvUrl: (applicationId) => `/api/applications/${applicationId}/cv`,
  cvPassages: (applicationId) => request(`/applications/${applicationId}/cv/passages`),
  notes: (applicationId) => request(`/applications/${applicationId}/notes`),
  addNote: (applicationId, body) =>
    request(`/applications/${applicationId}/notes`, { method: "POST", json: { body } }),
  editNote: (applicationId, noteId, body) =>
    request(`/applications/${applicationId}/notes/${noteId}`, { method: "PATCH", json: { body } }),
  deleteNote: (applicationId, noteId) =>
    request(`/applications/${applicationId}/notes/${noteId}`, { method: "DELETE" }),
  activity: (filters) => request(`/activity${query(filters)}`),
  activityFilters: () => request("/activity/filters"),
  activityCsvUrl: (filters) => `/api/activity/export.csv${query(filters)}`,
};
