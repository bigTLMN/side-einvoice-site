const BARE_ASSET_ICONS = new Set([
  "/assets/apple-touch-icon.png",
  "/assets/icon-192.png",
  "/assets/icon-512.png",
  "/assets/favicon.svg",
]);
const HSTS = "max-age=31536000; includeSubDomains";

function withSiteHeaders(resp) {
  const headers = new Headers(resp.headers);
  headers.set("Strict-Transport-Security", HSTS);
  headers.set("Cache-Control", "no-store");
  headers.set("CDN-Cache-Control", "no-store");
  headers.set("Cloudflare-CDN-Cache-Control", "no-store");
  return new Response(resp.body, {
    status: resp.status,
    statusText: resp.statusText,
    headers,
  });
}

export default {
  async fetch(request) {
    const url = new URL(request.url);
    if (!BARE_ASSET_ICONS.has(url.pathname) || url.search) {
      return fetch(request);
    }
    url.searchParams.set("cdn", "origin");
    const upstream = await fetch(url.toString(), {
      method: request.method,
      headers: request.headers,
      redirect: "manual",
    });
    return withSiteHeaders(upstream);
  },
};
