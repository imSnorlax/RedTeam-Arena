import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "./client";

describe("Arena API client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
  });
  it("uses Arena's same-origin API and session bearer token", async () => {
    sessionStorage.setItem("arena_access_token", "test-session");
    const fetchMock = vi
      .fn()
      .mockResolvedValue(new Response(JSON.stringify({ status: "ready" }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await expect(api("/workspaces/w/training")).resolves.toEqual({ status: "ready" });
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/workspaces/w/training");
    expect(fetchMock.mock.calls[0][1].headers.get("Authorization")).toBe("Bearer test-session");
  });
  it("surfaces backend errors as structured API errors", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          new Response(JSON.stringify({ detail: "VulnArena is unreachable" }), { status: 503 }),
        ),
    );
    await expect(api("/workspaces/w/training")).rejects.toMatchObject<ApiError>({
      status: 503,
      message: "VulnArena is unreachable",
    });
  });
});

describe("Unreachable services", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });
  it("reports a proxy returning HTML instead of profile JSON", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("<html>Frontend</html>")));
    await expect(api("/me")).rejects.toMatchObject({ status: 0, message: expect.stringContaining("proxy") });
  });
  it("bounds a stalled Gemini request without retrying the POST", async () => {
    vi.useFakeTimers();
    const fetchMock = vi.fn(
      (_path, options) =>
        new Promise((_resolve, reject) =>
          options.signal.addEventListener("abort", () => reject(new Error("aborted"))),
        ),
    );
    vi.stubGlobal("fetch", fetchMock);
    const assertion = expect(api("/findings/f/assistant/analyze", { method: "POST" })).rejects.toMatchObject({
      status: 408,
    });
    await vi.advanceTimersByTimeAsync(60000);
    await assertion;
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
