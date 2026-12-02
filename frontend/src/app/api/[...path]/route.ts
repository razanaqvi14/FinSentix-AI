import type { NextRequest } from "next/server";

// Forwards /api/* to the FastAPI service. Reading API_URL per request (not at
// build time) means the same image works locally, in Docker Compose and on
// Render, where API_URL is the private service's host:port.
function apiBase() {
  const raw = process.env.API_URL ?? "http://localhost:8000";
  return /^https?:\/\//.test(raw) ? raw : `http://${raw}`;
}

// Hop-by-hop headers and ones fetch() already handled (it decompresses bodies).
const DROPPED_REQUEST_HEADERS = ["host", "connection", "content-length"];
const DROPPED_RESPONSE_HEADERS = ["content-encoding", "content-length", "transfer-encoding", "connection"];

async function forward(request: NextRequest, context: RouteContext<"/api/[...path]">) {
  const { path } = await context.params;
  const target = new URL(`/api/${path.map(encodeURIComponent).join("/")}`, apiBase());
  target.search = request.nextUrl.search;

  const headers = new Headers(request.headers);
  for (const name of DROPPED_REQUEST_HEADERS) headers.delete(name);
  // The shared secret lives only on the server; browsers never see it.
  headers.delete("x-api-key");
  if (process.env.API_KEY) headers.set("x-api-key", process.env.API_KEY);

  const hasBody = request.method !== "GET" && request.method !== "HEAD";
  const init: RequestInit & { duplex?: "half" } = {
    method: request.method,
    headers,
    redirect: "manual",
    cache: "no-store",
    ...(hasBody ? { body: request.body, duplex: "half" } : {}),
  };

  let upstream: Response;
  try {
    upstream = await fetch(target, init);
  } catch {
    return Response.json(
      { detail: "The analysis service isn't reachable right now. Try again in a minute." },
      { status: 502 },
    );
  }

  const responseHeaders = new Headers(upstream.headers);
  for (const name of DROPPED_RESPONSE_HEADERS) responseHeaders.delete(name);
  return new Response(upstream.body, { status: upstream.status, headers: responseHeaders });
}

export { forward as GET, forward as POST, forward as DELETE };
