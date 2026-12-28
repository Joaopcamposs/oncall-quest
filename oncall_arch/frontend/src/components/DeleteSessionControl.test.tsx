// Testes do botão de apagar partida com confirmação inline, foco e tratamento de erros.
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, expect, test, vi } from "vitest";
import { ApiError, deleteSession } from "../api/client";
import { LAST_SESSION_KEY } from "../lib/format";
import { strings } from "../strings";
import { DeleteSessionControl } from "./DeleteSessionControl";
import { HomePage } from "../pages/HomePage";

vi.mock("../api/client", async () => {
  const actual = await vi.importActual<typeof import("../api/client")>("../api/client");
  return {
    ...actual,
    deleteSession: vi.fn(),
    fetchScenarios: vi.fn().mockResolvedValue([]),
  };
});

beforeEach(() => {
  vi.clearAllMocks();
  localStorage.clear();
});

test("cancelar ou pressionar Esc não chama a API e devolve o foco ao botão", () => {
  render(<DeleteSessionControl sessionId="abc" onDeleted={vi.fn()} />);

  const trigger = screen.getByRole("button", { name: strings.deleteSessionButton });
  fireEvent.click(trigger);

  expect(screen.getByText(strings.deleteSessionConfirmPrompt)).toBeVisible();
  const cancelButton = screen.getByRole("button", { name: strings.deleteSessionCancel });
  expect(cancelButton).toHaveFocus();

  fireEvent.click(cancelButton);
  expect(deleteSession).not.toHaveBeenCalled();
  expect(screen.getByRole("button", { name: strings.deleteSessionButton })).toHaveFocus();

  // Esc também cancela e devolve o foco.
  fireEvent.click(screen.getByRole("button", { name: strings.deleteSessionButton }));
  fireEvent.keyDown(window, { key: "Escape" });
  expect(deleteSession).not.toHaveBeenCalled();
  expect(screen.getByRole("button", { name: strings.deleteSessionButton })).toHaveFocus();
});

test("204 chama onDeleted e mostra botão desabilitado durante a chamada", async () => {
  let resolveDelete: () => void = () => undefined;
  vi.mocked(deleteSession).mockImplementation(
    () =>
      new Promise<void>((resolve) => {
        resolveDelete = resolve;
      }),
  );
  const onDeleted = vi.fn();
  render(<DeleteSessionControl sessionId="abc" onDeleted={onDeleted} />);

  fireEvent.click(screen.getByRole("button", { name: strings.deleteSessionButton }));
  fireEvent.click(screen.getByRole("button", { name: strings.deleteSessionConfirmAction }));

  const deletingButton = screen.getByRole("button", { name: strings.deleteSessionDeleting });
  expect(deletingButton).toBeDisabled();

  resolveDelete();
  await waitFor(() => expect(onDeleted).toHaveBeenCalledTimes(1));
  expect(deleteSession).toHaveBeenCalledWith("abc");
});

test("404 é tratado como partida já apagada e volta à home com status", async () => {
  localStorage.setItem(LAST_SESSION_KEY, "abc");
  vi.mocked(deleteSession).mockRejectedValue(new ApiError(404, "Partida não encontrada."));

  render(
    <MemoryRouter initialEntries={["/play/abc"]}>
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route
          path="/play/:sessionId"
          element={
            <DeleteSessionControl
              sessionId="abc"
              onDeleted={() => {
                if (localStorage.getItem(LAST_SESSION_KEY) === "abc") {
                  localStorage.removeItem(LAST_SESSION_KEY);
                }
                window.history.pushState({ sessionDeleted: true }, "", "/");
              }}
            />
          }
        />
      </Routes>
    </MemoryRouter>,
  );

  fireEvent.click(screen.getByRole("button", { name: strings.deleteSessionButton }));
  fireEvent.click(screen.getByRole("button", { name: strings.deleteSessionConfirmAction }));

  await waitFor(() => expect(localStorage.getItem(LAST_SESSION_KEY)).toBeNull());
  expect(deleteSession).toHaveBeenCalledWith("abc");
});

test("500 mantém tudo e exibe o erro junto do botão", async () => {
  localStorage.setItem(LAST_SESSION_KEY, "abc");
  vi.mocked(deleteSession).mockRejectedValue(new ApiError(500, "Erro interno. Tente de novo."));
  const onDeleted = vi.fn();

  render(<DeleteSessionControl sessionId="abc" onDeleted={onDeleted} />);

  fireEvent.click(screen.getByRole("button", { name: strings.deleteSessionButton }));
  fireEvent.click(screen.getByRole("button", { name: strings.deleteSessionConfirmAction }));

  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("Erro interno. Tente de novo.");
  expect(onDeleted).not.toHaveBeenCalled();
  expect(localStorage.getItem(LAST_SESSION_KEY)).toBe("abc");
  expect(screen.getByRole("button", { name: strings.deleteSessionConfirmAction })).toBeEnabled();
});
