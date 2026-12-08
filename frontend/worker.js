function jsonError(status, detail) {
  return Response.json(
    { error: "APIProxyError", detail },
    { status, headers: { "Cache-Control": "no-store" } },
  );
}

function getApiTarget(requestUrl, configuredBaseUrl) {
  let base;
  try {
    base = new URL(configuredBaseUrl);
  } catch {
    return null;
  }

  if (
    base.protocol !== "https:"
    || base.username
    || base.password
    || base.search
    || base.hash
    || base.host === requestUrl.host
  ) {
    return null;
  }

  const configuredPath = base.pathname.replace(/\/+$/, "");
  const apiPath = configuredPath.endsWith("/api") ? configuredPath : `${configuredPath}/api`;
  const requestPath = requestUrl.pathname.slice("/api".length);
  const target = new URL(base.origin);
  target.pathname = `${apiPath}${requestPath}`;
  target.search = requestUrl.search;
  return target;
}

export default {
  async fetch(request, env) {
    const requestUrl = new URL(request.url);
    if (!requestUrl.pathname.startsWith("/api/")) {
      return env.ASSETS.fetch(request);
    }

    if (!env.API_BASE_URL) {
      return jsonError(503, "The backend API is not configured for this deployment.");
    }

    const target = getApiTarget(requestUrl, env.API_BASE_URL);
    if (!target) {
      return jsonError(503, "The configured backend API URL is invalid.");
    }

    return fetch(new Request(target, request));
  },
};
