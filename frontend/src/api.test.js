import { describe, expect, it, vi } from "vitest";
import { api } from "./api";

describe("API adapter", () => {
  it("decodes successful JSON responses", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue({ ok: true, json: async () => ({ status: "ok" }) }),
    );
    await expect(api("/api/v1/health")).resolves.toEqual({ status: "ok" });
    expect(fetch).toHaveBeenCalledWith("/api/v1/health", { headers: {} });
  });
  it("surfaces structured backend problems", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 422,
        json: async () => ({
          problems: [{ message: "Unsupported trainer" }],
        }),
      }),
    );
    await expect(api("/api/v1/battles/simulate")).rejects.toThrow(
      "Unsupported trainer",
    );
  });
});
