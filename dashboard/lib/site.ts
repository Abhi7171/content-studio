/** Public origin of the dashboard. Behind Railway's proxy, req.url is the
 *  container's bind address (0.0.0.0:8080), so never build redirects from it. */
export function siteOrigin(headers: Headers): string {
  if (process.env.SITE_URL) return process.env.SITE_URL.replace(/\/$/, "");
  const host = headers.get("x-forwarded-host") ?? headers.get("host") ?? "localhost:3000";
  const proto = headers.get("x-forwarded-proto") ?? (host.startsWith("localhost") ? "http" : "https");
  return `${proto}://${host}`;
}
