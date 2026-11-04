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

async function request(path, { method = "GET", json, body } = {}) {
  const init = { method, headers: {} };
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
    throw new ApiError(
      describe(data && data.detail, `Request failed (${response.status})`),
      response.status
    );
  }
  return data;
}

export const api = {
  // public
  publicJobs: () => request("/public/jobs"),
  publicJob: (id) => request(`/public/jobs/${id}`),
  applicationStatus: (token) =>
    request(`/public/applications/status/${encodeURIComponent(token)}`),
  apply: (jobId, formData) =>
    request(`/jobs/${jobId}/applications`, { method: "POST", body: formData }),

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
  bulkDecision: (jobId, applicationIds, decision, decidedBy, reason) =>
    request(`/jobs/${jobId}/shortlist/bulk`, {
      method: "POST",
      json: {
        application_ids: applicationIds,
        decision,
        decided_by: decidedBy,
        ...(reason ? { reason } : {}),
      },
    }),
  compare: (jobId, ids, reveal = false) =>
    request(`/jobs/${jobId}/compare?ids=${ids.join(",")}${reveal ? "&reveal=true" : ""}`),

  rubrics: (jobId) => request(`/jobs/${jobId}/rubrics`),
  rubric: (jobId, version) =>
    request(`/jobs/${jobId}/rubric${version ? `?version=${version}` : ""}`),
  generateRubric: (jobId) => request(`/jobs/${jobId}/rubric/generate`, { method: "POST" }),
  saveRubric: (rubricId, payload) =>
    request(`/rubrics/${rubricId}`, { method: "PUT", json: payload }),
  approveRubric: (rubricId, approvedBy) =>
    request(`/rubrics/${rubricId}/approve`, { method: "POST", json: { approved_by: approvedBy } }),
  reviseRubric: (rubricId) => request(`/rubrics/${rubricId}/revise`, { method: "POST" }),
};
