import { createExecutionContext, createScheduledController } from "cloudflare:test";
import { env, exports } from "cloudflare:workers";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import worker from "../src/index";
import { cacheControlFor, isPublicRead } from "../src/policy";

const EDGE = "https://bfilm-api.example.workers.dev";
const EXPLORE = `${EDGE}/api/takes/explore/`;

let sent: Request[] = [];
let sentBody = "";
let reply: () => Response | Promise<Response>;

beforeEach(() => {
  sent = [];
  sentBody = "";
  reply = () => Response.json([{ id: 1 }], { headers: { Vary: "Accept, origin" } });
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const request = new Request(input as RequestInfo, init as RequestInit);
    sent.push(request);
    sentBody = await request.clone().text();
    return reply();
  });
  vi.spyOn(console, "error").mockImplementation(() => {});
  vi.spyOn(console, "info").mockImplementation(() => {});
});
afterEach(() => vi.restoreAllMocks());

const viaEdge = (url: string, init?: RequestInit) => exports.default.fetch(new Request(url, init));
const fromCachedPart = (path: string) => exports.PublicReads.fetch(new Request(EDGE + path));

describe("what may be shared between visitors", () => {
  it("is a plain read of a public route", () => {
    expect(isPublicRead(new Request(EXPLORE))).toBe(true);
  });

  it.each([
    ["a token", { headers: { Authorization: "Token abc" } }],
    ["a cookie", { headers: { Cookie: "sessionid=1" } }],
    ["a byte range", { headers: { Range: "bytes=0-9" } }],
    ["a write", { method: "POST" }],
  ])("is never a request with %s", (_, init) => {
    expect(isPublicRead(new Request(EXPLORE, init))).toBe(false);
  });

  it.each([
    "/api/account/profile", "/api/account/login", "/api/account/users/4", "/api/messaging/conversations/",
    "/api/social/notifications", "/api/social/me/connections", "/api/lists/watched/", "/api/challenges/mine/",
    "/api/takes/me/takes/", "/api/takes/saved/", "/api/takes/friends/takes/", "/api/takes/films/tt1/friends/",
    "/api/takes/leaderboard/", "/api/movie-lists/", "/api/movie-lists/saved/", "/api/movie-lists/friends/",
    "/api/takes/explore/../me/", "/api/takes/explore/x",
  ])("does not include %s", (path) => {
    expect(cacheControlFor(path)).toBeNull();
  });

  it.each([
    "/api/takes/top/", "/api/takes/topics/trending/", "/api/takes/takes/12/", "/api/takes/films/tt0434409/takes/",
    "/api/movie-lists/3/", "/api/movie-lists/3/comments/", "/api/films/popular/", "/api/films/search",
    "/api/films/tt0434409/", "/api/films/tt0434409/stills/", "/api/films/people/nm0000206/",
    "/api/films/people/photo/abcdefghij12.jpg", "/api/articles/", "/api/upcoming/",
  ])("includes %s", (path) => {
    expect(cacheControlFor(path)).toContain("public, max-age=");
  });
});

describe("the cached part", () => {
  const edgePolicy = (response: Response) => response.headers.get("Cloudflare-CDN-Cache-Control");

  it("keeps a good answer for its route's time", async () => {
    const response = await fromCachedPart("/api/takes/explore/");
    expect(edgePolicy(response)).toContain("max-age=60,");
    expect(response.headers.has("Vary")).toBe(false);
  });

  it.each([
    ["an error", () => Response.json({}, { status: 500 })],
    ["a throttled answer", () => Response.json({}, { status: 429 })],
    ["a missing page", () => Response.json({}, { status: 404 })],
    ["a web page", () => new Response("<html>", { headers: { "Content-Type": "text/html" } })],
    ["an answer that sets a cookie", () => Response.json([], { headers: { "Set-Cookie": "a=1" } })],
  ])("never keeps %s", async (_, answer) => {
    reply = answer;
    expect(edgePolicy(await fromCachedPart("/api/takes/explore/"))).toBe("no-store");
  });
});

describe("the gateway", () => {
  it("passes a member's request on with the token, and tells browsers not to keep it", async () => {
    const response = await viaEdge(EXPLORE, { headers: { Authorization: "Token abc" } });
    expect(sent).toHaveLength(1);
    expect(sent[0].url).toBe(`${env.ORIGIN}/api/takes/explore/`);
    expect(sent[0].headers.get("Authorization")).toBe("Token abc");
    expect(response.headers.get("Cache-Control")).toBe("private, no-store");
  });

  it("answers a guest with CORS open even when the read had no Origin", async () => {
    const response = await viaEdge(`${EXPLORE}?tag=review&before=9`);
    expect(await response.json()).toEqual([{ id: 1 }]);
    expect(sent[0].url).toBe(`${env.ORIGIN}/api/takes/explore/?before=9&tag=review`);
    expect(response.headers.get("Access-Control-Allow-Origin")).toBe("*");
    expect(response.headers.get("Cache-Control")).toBe("private, no-store");
    expect(response.headers.has("Cloudflare-CDN-Cache-Control")).toBe(false);
  });

  it.each([
    ["guest", {}],
    ["member", { Authorization: "Token abc" }],
  ])("gives Django the real address of a %s, not a claimed one", async (_, extra) => {
    await viaEdge(EXPLORE, {
      headers: { "CF-Connecting-IP": "203.0.113.7", "X-Forwarded-For": "1.1.1.1", ...extra },
    });
    expect(sent[0].headers.get("X-Forwarded-For")).toBe("203.0.113.7");
  });

  it("passes writes on with their body and status", async () => {
    reply = () => Response.json({ code: "bad" }, { status: 400 });
    const response = await viaEdge(`${EDGE}/api/account/login`, { method: "POST", body: "email=a" });
    expect(sent[0].method).toBe("POST");
    expect(sentBody).toBe("email=a");
    expect(response.status).toBe(400);
  });

  it("lets browsers keep photos", async () => {
    reply = () =>
      new Response("x", { headers: { "Content-Type": "image/jpeg", "Cache-Control": "public, max-age=2592000" } });
    const response = await viaEdge(`${EDGE}/api/films/people/photo/abcdefghij12.jpg`);
    expect(response.headers.get("Cache-Control")).toBe("public, max-age=2592000");
  });

  it("answers a preflight without waking Django", async () => {
    const response = await viaEdge(EXPLORE, {
      method: "OPTIONS",
      headers: { Origin: "https://app.example", "Access-Control-Request-Method": "GET" },
    });
    expect(response.status).toBe(204);
    expect(response.headers.get("Access-Control-Allow-Headers")).toContain("authorization");
    expect(sent).toHaveLength(0);
  });

  it("sends the admin to Django's own address", async () => {
    const response = await viaEdge(`${EDGE}/admin/?a=1`, { redirect: "manual" });
    expect(response.status).toBe(307);
    expect(response.headers.get("Location")).toBe(`${env.ORIGIN}/admin/?a=1`);
  });

  it("answers in the API's error shape when Django cannot be reached", async () => {
    reply = () => Promise.reject(new Error("down"));
    const response = await viaEdge(EXPLORE, { headers: { Authorization: "Token abc" } });
    expect(response.status).toBe(502);
    expect(await response.json()).toMatchObject({ code: "origin_unreachable" });
    expect(response.headers.get("Access-Control-Allow-Origin")).toBe("*");
  });
});

describe("keeping Render awake", () => {
  const tick = () => worker.scheduled(createScheduledController({ cron: "*/10 * * * *" }), env, createExecutionContext());

  it("calls the page that needs no database", async () => {
    reply = () => new Response(null, { status: 302, headers: { Location: "https://app.example" } });
    await tick();
    expect(sent.map((request) => request.url)).toEqual([`${env.ORIGIN}/join/`]);
  });

  it("fails loudly, so it shows in the Cron history", async () => {
    reply = () => new Response(null, { status: 503 });
    await expect(tick()).rejects.toThrow("keep_awake failed");
  });
});
