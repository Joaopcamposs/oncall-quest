// Setup do Vitest: jest-dom, servidor MSW e limpeza de estado entre testes.
import "@testing-library/jest-dom/vitest";
import { afterAll, afterEach, beforeAll, beforeEach, vi } from "vitest";
import { cleanup } from "@testing-library/react";
import { server } from "../mocks/server";
import { resetMockState } from "../mocks/handlers";

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
beforeEach(() => void vi.spyOn(window, "scrollTo").mockImplementation(() => {})); // o jsdom não implementa rolagem
afterEach(() => {
  cleanup();
  server.resetHandlers();
  resetMockState();
  localStorage.clear();
});
afterAll(() => server.close());
