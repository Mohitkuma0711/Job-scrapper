import axios from "axios";

const STORAGE_KEY = "resume-autoapply-session";

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "/api",
});

export function readSession() {
  const rawValue = localStorage.getItem(STORAGE_KEY);
  if (!rawValue) {
    return null;
  }

  try {
    return JSON.parse(rawValue);
  } catch {
    localStorage.removeItem(STORAGE_KEY);
    return null;
  }
}

export function writeSession(session) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
}

export function clearSession() {
  localStorage.removeItem(STORAGE_KEY);
}

export function extractApiError(error) {
  const detail = error?.response?.data?.detail;
  if (typeof detail === "string") {
    return detail;
  }

  if (Array.isArray(detail) && detail.length) {
    const firstIssue = detail[0];
    const issuePath = Array.isArray(firstIssue?.loc) ? firstIssue.loc.slice(1).join(".") : "";
    const issueMessage = firstIssue?.msg || "Invalid request payload.";
    return issuePath ? `${issuePath}: ${issueMessage}` : issueMessage;
  }

  if (detail?.message) {
    return detail.message;
  }

  return error?.response?.data?.error || error?.message || "Something went wrong.";
}

api.interceptors.request.use((config) => {
  const session = readSession();
  if (session?.token) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${session.token}`;
  }
  
  // Don't set Content-Type for FormData - let axios handle it with proper boundary
  if (config.data instanceof FormData) {
    delete config.headers["Content-Type"];
  }
  
  return config;
});
