// Shared with YuE2-Kit. Classify replies to a caller's request so a hosted
// frontend can explain why a pack route is unavailable.
const PACK = "ACE Music Kit";

// host is "civitai" when Comfy on Civitai said so, otherwise "other".
export class RouteUnavailable extends Error {
  constructor(host = "other") {
    const reason = `it needs the ${PACK} server routes`;
    super(`Not available on this host: ${reason}.`);
    this.name = "RouteUnavailable";
    this.reason = reason;
    this.host = host;
  }
}

// "civitai", "other", or null when the route answered. The pack's own
// handlers report errors as JSON, never as a plain 404.
export async function unavailableHost(response) {
  if (response?.status === 501) {
    const body = await response.clone().json().catch(() => null);
    return body?.error?.type === "backend_route_unavailable" ? "civitai" : null;
  }
  return response?.status === 404 && !(response.headers?.get("content-type") ?? "").includes("json") ? "other" : null;
}

export async function routeUnavailable(response) {
  return (await unavailableHost(response)) !== null;
}

// Use as `await requireRoute(await api.fetchApi(path, options))`.
export async function requireRoute(response) {
  const host = await unavailableHost(response);
  if (host) throw new RouteUnavailable(host);
  return response;
}
