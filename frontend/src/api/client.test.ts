import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiRequest } from "./client";

const fetchMock = vi.fn();

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

function jsonResponse(body: unknown, init: ResponseInit = {}): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "content-type": "application/json" },
    ...init,
  });
}

describe("apiRequest", () => {
  it("sends credentials and parses JSON on success", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ ok: true }));
    const data = await apiRequest<{ ok: boolean }>("/x");
    expect(data).toEqual({ ok: true });
    const init = fetchMock.mock.calls[0]![1] as RequestInit;
    expect(init.credentials).toBe("include");
  });

  it("returns undefined for 204", async () => {
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    const data = await apiRequest<void>("/x", { method: "DELETE" });
    expect(data).toBeUndefined();
  });

  it("appends query parameters and skips undefined/null", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({}));
    await apiRequest<unknown>("/x", {
      query: { a: 1, b: undefined, c: null, d: "z" },
    });
    const url = fetchMock.mock.calls[0]![0] as string;
    expect(url).toBe("/x?a=1&d=z");
  });

  it("throws ApiError with detail on non-2xx", async () => {
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ detail: "nope" }), {
        status: 401,
        headers: { "content-type": "application/json" },
      }),
    );
    const err = await apiRequest("/x").catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 401, detail: "nope" });
  });
});
