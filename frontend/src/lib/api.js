import axios from "axios";
import { supabase } from "./supabase";

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "/api",
});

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

export function isResumeRequired(error) {
  return error?.response?.data?.detail?.code === "RESUME_REQUIRED";
}

api.interceptors.request.use(async (config) => {
  const { data } = await supabase?.auth.getSession() || { data: { session: null } };
  if (data.session?.access_token) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${data.session.access_token}`;
  }

  // Don't set Content-Type for FormData - let axios handle it with proper boundary
  if (config.data instanceof FormData) {
    delete config.headers["Content-Type"];
  }

  return config;
});

let refreshPromise = null;

async function refreshAccessToken() {
  if (!supabase) {
    return null;
  }
  if (!refreshPromise) {
    refreshPromise = supabase.auth
      .refreshSession()
      .then(({ data, error }) => (error ? null : data?.session?.access_token || null))
      .catch(() => null)
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error?.config;
    if (error?.response?.status !== 401 || !originalRequest || originalRequest._retry) {
      return Promise.reject(error);
    }

    originalRequest._retry = true;
    const accessToken = await refreshAccessToken();
    if (accessToken) {
      originalRequest.headers = originalRequest.headers || {};
      originalRequest.headers.Authorization = `Bearer ${accessToken}`;
      return api(originalRequest);
    }

    await supabase?.auth.signOut().catch(() => {});
    if (typeof window !== "undefined" && window.location.pathname !== "/") {
      window.location.replace("/");
    }
    return Promise.reject(error);
  },
);
