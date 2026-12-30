// Serves the static React build and proxies /api to the Django API on
// Vercel, so the public site is a single pages.dev address.
const API_ORIGIN = "https://spotter-truck-routing-api-mu.vercel.app";

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname.startsWith("/api/")) {
      const target = API_ORIGIN + url.pathname + url.search;
      return fetch(target, {
        method: request.method,
        headers: request.headers,
      });
    }
    return env.ASSETS.fetch(request);
  },
};
