// Testes do painel da chave do Gemini (LlmKeyPanel): visibilidade, envio, limpeza, privacidade e remoção.
import { QueryClient, QueryClientProvider, type UseMutationResult } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { vi } from "vitest";
import { server } from "../mocks/server";
import { LlmKeyPanel } from "./LlmKeyPanel";

let saveMutation: UseMutationResult<unknown, unknown, unknown, unknown> | null = null;
let mutationCallIndex = 0;

vi.mock("@tanstack/react-query", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@tanstack/react-query")>();
  return {
    ...actual,
    useMutation: ((options: Parameters<typeof actual.useMutation>[0], qc?: Parameters<typeof actual.useMutation>[1]) => {
      const result = actual.useMutation(options, qc);
      if (mutationCallIndex % 2 === 0) {
        saveMutation = result as UseMutationResult<unknown, unknown, unknown, unknown>;
      }
      mutationCallIndex += 1;
      return result;
    }) as typeof actual.useMutation,
  };
});

function renderPanel(sessionId = "sess-1") {
  mutationCallIndex = 0;
  saveMutation = null;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <LlmKeyPanel sessionId={sessionId} />
    </QueryClientProvider>,
  );
}

describe("LlmKeyPanel", () => {
  it("hides panel when llm_available and default_judge are false", async () => {
    server.use(http.get("/api/config", () => HttpResponse.json({ llm_available: false, default_judge: false })));
    const { container } = renderPanel();

    await waitFor(() => {
      expect(container).toBeEmptyDOMElement();
    });
    expect(screen.queryByLabelText(/Chave do Gemini/i)).not.toBeInTheDocument();
  });

  it("shows privacy notice when default_judge is true even with llm_available false", async () => {
    server.use(http.get("/api/config", () => HttpResponse.json({ llm_available: false, default_judge: true })));
    renderPanel();

    expect(
      await screen.findByText("Suas respostas são enviadas ao Google Gemini para a correção da nota."),
    ).toBeInTheDocument();
    expect(screen.queryByLabelText(/Chave do Gemini/i)).not.toBeInTheDocument();
  });

  it("clears input after submit and shows masked", async () => {
    server.use(
      http.get("/api/config", () => HttpResponse.json({ llm_available: true })),
      http.get("/api/sessions/sess-1/llm-key", () =>
        HttpResponse.json({ enabled: false, masked: null, expires_at: null }),
      ),
      http.post("/api/sessions/sess-1/llm-key", () =>
        HttpResponse.json({
          enabled: true,
          masked: "AIza…9xQ",
          expires_at: "2026-12-17T15:37:45Z",
        }),
      ),
    );

    renderPanel();
    const input = await screen.findByLabelText(/Chave do Gemini/i);
    expect(input).toHaveAttribute("type", "password");
    expect(input).toHaveAttribute("autocomplete", "off");
    expect(screen.getByText(/A chave é usada só para corrigir a nota ao fim de cada etapa\./i)).toBeInTheDocument();
    expect(screen.getByText(/plano gratuito do Gemini/i)).toBeInTheDocument();

    const secret = "AIzaSyTestSecretKey1239xQ";
    await userEvent.type(input, secret);
    await userEvent.click(screen.getByRole("button", { name: "Usar minha chave" }));

    expect(await screen.findByText(/AIza…9xQ/)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Chave do Gemini/i)).not.toBeInTheDocument();
    await waitFor(() => {
      expect(saveMutation?.variables).toBeUndefined();
      expect(saveMutation?.status).toBe("idle");
    });
  });

  it("never writes key to localStorage or sessionStorage", async () => {
    const setItemSpy = vi.spyOn(Storage.prototype, "setItem");
    server.use(
      http.get("/api/config", () => HttpResponse.json({ llm_available: true })),
      http.get("/api/sessions/sess-1/llm-key", () =>
        HttpResponse.json({ enabled: false, masked: null, expires_at: null }),
      ),
      http.post("/api/sessions/sess-1/llm-key", () =>
        HttpResponse.json({
          enabled: true,
          masked: "AIza…9xQ",
          expires_at: "2026-12-17T15:37:45Z",
        }),
      ),
    );

    renderPanel();
    const secret = "AIzaSyNeverPersistThisKey9xQ";
    const input = await screen.findByLabelText(/Chave do Gemini/i);
    await userEvent.type(input, secret);
    await userEvent.click(screen.getByRole("button", { name: "Usar minha chave" }));
    await screen.findByText(/AIza…9xQ/);

    for (const [, value] of setItemSpy.mock.calls) {
      expect(value).not.toContain(secret);
    }
    expect(setItemSpy).not.toHaveBeenCalled();
    setItemSpy.mockRestore();
  });

  it("forget calls DELETE and shows enabled false", async () => {
    let deleted = false;
    server.use(
      http.get("/api/config", () => HttpResponse.json({ llm_available: true })),
      http.get("/api/sessions/sess-1/llm-key", () =>
        HttpResponse.json(
          deleted
            ? { enabled: false, masked: null, expires_at: null }
            : { enabled: true, masked: "AIza…9xQ", expires_at: "2026-12-17T15:37:45Z" },
        ),
      ),
      http.delete("/api/sessions/sess-1/llm-key", () => {
        deleted = true;
        return new HttpResponse(null, { status: 204 });
      }),
    );

    renderPanel();
    expect(await screen.findByText(/AIza…9xQ/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Esquecer chave" }));

    expect(await screen.findByLabelText(/Chave do Gemini/i)).toBeInTheDocument();
    expect(deleted).toBe(true);
  });

  it("shows invalid key message on 422 and keeps panel on 502 and 503", async () => {
    server.use(
      http.get("/api/config", () => HttpResponse.json({ llm_available: true })),
      http.get("/api/sessions/sess-1/llm-key", () =>
        HttpResponse.json({ enabled: false, masked: null, expires_at: null }),
      ),
      http.post("/api/sessions/sess-1/llm-key", () =>
        HttpResponse.json({ error: "Chave inválida" }, { status: 422 }),
      ),
    );

    renderPanel();
    const input = await screen.findByLabelText(/Chave do Gemini/i);
    await userEvent.type(input, "bad-key");
    await userEvent.click(screen.getByRole("button", { name: "Usar minha chave" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Chave do Gemini inválida.");
    expect((screen.getByLabelText(/Chave do Gemini/i) as HTMLInputElement).value).toBe("");

    server.use(
      http.post("/api/sessions/sess-1/llm-key", () =>
        HttpResponse.json(
          { error: "Não consegui falar com o Gemini agora. Tente de novo em instantes." },
          { status: 502 },
        ),
      ),
    );
    await userEvent.type(screen.getByLabelText(/Chave do Gemini/i), "retry-key");
    await userEvent.click(screen.getByRole("button", { name: "Usar minha chave" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não consegui falar com o Gemini agora. Tente de novo em instantes.",
    );
    expect(screen.getByLabelText(/Chave do Gemini/i)).toBeInTheDocument();

    server.use(
      http.post("/api/sessions/sess-1/llm-key", () =>
        HttpResponse.json({ error: "LLM indisponível neste servidor." }, { status: 503 }),
      ),
    );
    await userEvent.type(screen.getByLabelText(/Chave do Gemini/i), "another-key");
    await userEvent.click(screen.getByRole("button", { name: "Usar minha chave" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("LLM indisponível neste servidor.");
    expect(screen.getByLabelText(/Chave do Gemini/i)).toBeInTheDocument();
  });
});
