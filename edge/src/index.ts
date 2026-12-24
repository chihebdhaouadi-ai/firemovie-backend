import { WorkerEntrypoint } from "cloudflare:workers";

import { cacheControlFor, isPublicRead } from "./policy";
import { TRANSLATE_PAGE_PATH, TRANSLATE_PATH, translate } from "./translate";

export { TranslationQuota, Translations } from "./translate";

// No database, so keeping Render awake does not keep the database busy.
const AWAKE_PATH = "/join/";

const EDGE_CACHE = "Cloudflare-CDN-Cache-Control";

const PREFLIGHT_HEADERS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "DELETE, GET, OPTIONS, PATCH, POST, PUT",
  "Access-Control-Allow-Headers":
    "accept, authorization, content-type, user-agent, x-csrftoken, x-requested-with",
  "Access-Control-Max-Age": "86400",
};

function log(level: "info" | "error", event: string, details: Record<string, unknown>) {
  console[level](JSON.stringify({ event, ...details }));
}

/** Django limits guests by address, so it must see the visitor's, not this Worker's. */
function visitorHeaders(source: Headers): Headers {
  const headers = new Headers(source);
  headers.delete("Forwarded");
  headers.delete("X-Real-IP");
  headers.set("X-Forwarded-For", source.get("CF-Connecting-IP") ?? "unknown");
  return headers;
}

/**
 * Reads that are the same for every guest. Workers Cache sits in front of this
 * entrypoint and does not tell callers apart, so only the gateway below may call it,
 * and only with requests that passed isPublicRead.
 */
export class PublicReads extends WorkerEntrypoint<Env> {
  async fetch(request: Request): Promise<Response> {
    const url = new URL(request.url);
    const answer = await fetch(this.env.ORIGIN + url.pathname + url.search, {
      headers: request.headers,
      redirect: "manual",
    });
    const type = answer.headers.get("Content-Type") ?? "";
    const policy = cacheControlFor(url.pathname);
    const keep =
      policy !== null &&
      answer.status === 200 &&
      !answer.headers.has("Set-Cookie") &&
      /^(application\/json|image\/)/.test(type);

    const response = new Response(answer.body, answer);
    response.headers.set(EDGE_CACHE, keep ? policy : "no-store");
    // Django varies on Origin and Accept; both are the same for every request here.
    response.headers.delete("Vary");
    return response;
  }
}

async function answer(request: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
  const url = new URL(request.url);
  if (isPublicRead(request)) {
    url.searchParams.sort();
    const response = await ctx.exports.PublicReads.fetch(
      new Request(url, {
        headers: {
          Accept: "application/json",
          "X-Forwarded-For": request.headers.get("CF-Connecting-IP") ?? "unknown",
        },
      }),
    );
    return new Response(response.body, response);
  }
  const target = env.ORIGIN + url.pathname + url.search;
  const headers = visitorHeaders(request.headers);
  const translates = url.pathname === TRANSLATE_PATH || TRANSLATE_PAGE_PATH.test(url.pathname);
  if (request.method === "POST" && translates) {
    headers.delete("Content-Length"); // set again from the body read there
    const response = await translate(request, ctx, (body) =>
      fetch(target, { method: "POST", headers, body, redirect: "manual" }),
    );
    return new Response(response.body, response);
  }
  const response = await fetch(new Request(target, request), { headers, redirect: "manual" });
  return new Response(response.body, response);
}

export default {
  async fetch(request, env, ctx): Promise<Response> {
    const url = new URL(request.url);
    // Admin and the landing page stay on Django's own address.
    if (!url.pathname.startsWith("/api/")) {
      return Response.redirect(env.ORIGIN + url.pathname + url.search, 307);
    }
    if (request.method === "OPTIONS" && request.headers.has("Access-Control-Request-Method")) {
      return new Response(null, { status: 204, headers: PREFLIGHT_HEADERS });
    }

    let response: Response;
    try {
      response = await answer(request, env, ctx);
    } catch (error) {
      log("error", "origin_unreachable", { path: url.pathname, message: String(error) });
      response = Response.json(
        { code: "origin_unreachable", detail: "The server did not answer. Try again." },
        { status: 502 },
      );
    }

    response.headers.set("Access-Control-Allow-Origin", "*");
    response.headers.delete(EDGE_CACHE);
    // A browser does not tell a guest's answer from a member's, so it keeps only photos.
    const isPhoto = response.ok && (response.headers.get("Content-Type") ?? "").startsWith("image/");
    if (!isPhoto) response.headers.set("Cache-Control", "private, no-store");
    return response;
  },

  async scheduled(controller, env): Promise<void> {
    const started = Date.now();
    // A sleeping instance needs about a minute to start.
    const response = await fetch(env.ORIGIN + AWAKE_PATH, {
      redirect: "manual",
      signal: AbortSignal.timeout(120_000),
    });
    await response.body?.cancel();
    const details = { status: response.status, ms: Date.now() - started, cron: controller.cron };
    if (response.status >= 400) throw new Error(`keep_awake failed: ${JSON.stringify(details)}`);
    log("info", "keep_awake", details);
  },
} satisfies ExportedHandler<Env>;
