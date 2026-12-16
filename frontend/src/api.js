const base = import.meta.env.VITE_API_URL || "";

export class ApiError extends Error {
  // Keep the HTTP status available for recovery while preparing messages for the UI.
  constructor(status, data) {
    // Domain errors and FastAPI validation errors use different field names.
    // Normalize them here so every form can show the same field-level feedback.
    const problems =
      data.problems ||
      (Array.isArray(data.detail)
        ? data.detail.map((p) => ({
            code: "VALIDATION",
            path: p.loc.join("."),
            message: p.msg,
          }))
        : [
            {
              code: data.code || "REQUEST_FAILED",
              path: "",
              message: data.detail || `Request failed (${status})`,
            },
          ]);

    super(
      problems
        .map((p) => `${p.path ? p.path + ": " : ""}${p.message}`)
        .join("\n"),
    );
    this.status = status;
    this.problems = problems;
  }
}

// Send a JSON request or raw save file and convert failures into ApiError objects.
export async function api(path, options = {}) {
  const headers =
    options.body && !(options.body instanceof Blob)
      ? { "Content-Type": "application/json" }
      : {};

  const response = await fetch(`${base}${path}`, { headers, ...options });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiError(response.status, data);
  return data;
}

// Read a resource relative to the current API version.
export const get = (path) => api(`/api/v1/${path}`);

// Submit a JSON payload to a versioned endpoint.
export const post = (path, body) =>
  api(`/api/v1/${path}`, { method: "POST", body: JSON.stringify(body) });

// Address the run by ID and send the full proposed revision.
export const saveRun = (run) =>
  api(`/api/v1/runs/${encodeURIComponent(run.id)}`, {
    method: "PUT",
    body: JSON.stringify(run),
  });

// Send the original save bytes so the server can verify block checksums.
export const upload = (file) =>
  api("/api/v1/imports/saves", { method: "POST", body: file });
