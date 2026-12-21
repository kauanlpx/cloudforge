import { describe, expect, it, vi } from "vitest";
import { ApiError, apiRequest } from "./lib/api";

describe("CloudForge API Client", () => {
  it("preserves HTTP status code on ApiError", () => {
    const err = new ApiError(403, "Permissão insuficiente");
    expect(err.status).toBe(403);
    expect(err.message).toBe("Permissão insuficiente");
  });

  it("formats FastAPI 422 validation detail arrays into readable text", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 422,
      json: async () => ({
        detail: [{ msg: "value is not a valid email address" }]
      })
    });
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiRequest("/auth/login", { method: "POST" })).rejects.toThrow(
      "value is not a valid email address"
    );
    vi.unstubAllGlobals();
  });
});
