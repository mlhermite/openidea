// @vitest-environment node
import { expect, it, vi } from "vitest";

it("always blocks background requests", async () => {
  const actual = await vi.importActual<typeof import("./backgroundRequests")>("./backgroundRequests");
  expect(actual.backgroundRequestsBlocked()).toBe(true);
});
