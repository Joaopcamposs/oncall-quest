// Testes do nome do jogador na Home, transcrição, replay, treino e validação 422.
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { server } from "../mocks/server";
import { loadPlayerName, savePlayerName } from "../lib/storage";
import { renderApp } from "../test/render";
import { Transcript } from "../components/Transcript";
import type { SessionRecording } from "../types";

const recordingWithName: SessionRecording = {
  session_id: "rec-nome",
  scenario_id: "natal-2026",
  stack: "python",
  created_at: "2026-12-27T13:57:56Z",
  practice_round_id: null,
  player_name: "Ana Paula",
  rounds: [
    {
      round_id: "r01",
      title: "Triagem",
      exact: true,
      steps: [
        {
          seq: 0,
          answered_at: "2026-12-27T13:58:14Z",
          seconds: 12,
          shown: [{ seq: 0, kind: "player", from: "player", text: "Olhando o Sentry." }],
          prompt: "O que você diz ao Rafael?",
          answer: "pool esgotado",
          opened: [],
        },
      ],
      closing: [],
      result: null,
    },
  ],
};

describe("nome do jogador", () => {
  it("envia player_name no POST, salva no localStorage e mostra nas falas no lugar de Você", async () => {
    let sentBody: unknown = null;
    server.use(
      http.post("/api/sessions", async ({ request }) => {
        sentBody = await request.clone().json();
        return undefined;
      }),
    );

    renderApp("/");
    const input = await screen.findByLabelText("Seu nome no plantão");
    expect(input).toHaveAttribute("maxlength", "40");
    expect(input).toHaveAttribute("autocomplete", "nickname");
    expect(screen.getByText(/Opcional. Aparece nas suas falas e fica gravado com a partida/)).toBeInTheDocument();

    await userEvent.type(input, "  Maria   Clara  ");
    await userEvent.keyboard("{Enter}");
    // Enter no campo não inicia partida.
    expect(sentBody).toBeNull();

    const startButtons = await screen.findAllByRole("button", { name: "Iniciar plantão" });
    await userEvent.click(startButtons[1]!); // piloto-turnos (grafo)

    await waitFor(() =>
      expect(sentBody).toEqual({
        scenario_id: "piloto-turnos",
        stack: "python",
        player_name: "Maria   Clara",
      }),
    );
    expect(loadPlayerName()).toBe("Maria   Clara");

    await screen.findByRole("heading", { name: "Triagem" });
    await userEvent.click(screen.getByRole("button", { name: "Responder ao Rafael" }));
    await userEvent.type(screen.getByRole("textbox"), "me dá 2 minutos");
    await userEvent.click(screen.getByRole("button", { name: "Enviar" }));

    const transcript = screen.getByRole("region", { name: "Conversa do plantão" });
    expect(await within(transcript).findByText("Maria Clara")).toBeInTheDocument();
    expect(within(transcript).queryByText("Você")).not.toBeInTheDocument();
  });

  it("omite player_name quando vazio e mantém Você como autor", async () => {
    let sentBody: unknown = null;
    server.use(
      http.post("/api/sessions", async ({ request }) => {
        sentBody = await request.clone().json();
        return undefined;
      }),
    );

    renderApp("/");
    const startButtons = await screen.findAllByRole("button", { name: "Iniciar plantão" });
    await userEvent.click(startButtons[1]!);

    await waitFor(() =>
      expect(sentBody).toEqual({ scenario_id: "piloto-turnos", stack: "python" }),
    );

    await screen.findByRole("heading", { name: "Triagem" });
    await userEvent.click(screen.getByRole("button", { name: "Responder ao Rafael" }));
    await userEvent.type(screen.getByRole("textbox"), "me dá 2 minutos");
    await userEvent.click(screen.getByRole("button", { name: "Enviar" }));

    const transcript = screen.getByRole("region", { name: "Conversa do plantão" });
    expect(await within(transcript).findByText("Você")).toBeInTheDocument();
  });

  it("na gravação mostra o nome salvo nela e não o do localStorage, e reaproveita no treino", async () => {
    savePlayerName("Outro Nome Local");
    let sentBody: unknown = null;
    server.use(
      http.get("/api/sessions/rec-nome/recording", () => HttpResponse.json(recordingWithName)),
      http.get("/api/sessions/rec-nome", () =>
        HttpResponse.json({
          scenario_id: "natal-2026",
          stack: "python",
          current_round_id: null,
          completed_round_ids: [],
          total_score: 0,
          total_max: 0,
          practice_round_id: null,
          player_name: "Ana Paula",
        }),
      ),
      http.post("/api/sessions", async ({ request }) => {
        sentBody = await request.clone().json();
        return undefined;
      }),
    );

    renderApp("/replay/rec-nome");
    expect(await screen.findByRole("heading", { name: "A Noite em que o Natal Quase Não Chegou" })).toBeInTheDocument();
    expect(screen.getAllByText("Ana Paula").length).toBeGreaterThanOrEqual(2);
    expect(screen.queryByText("Outro Nome Local")).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Treinar esta rodada" }));
    await waitFor(() =>
      expect(sentBody).toEqual({
        scenario_id: "natal-2026",
        stack: "python",
        round_id: "r01",
        player_name: "Ana Paula",
      }),
    );
  });

  it("exibe erro 422 quando o servidor rejeita o nome", async () => {
    server.use(
      http.post("/api/sessions", () =>
        HttpResponse.json(
          { error: "Nome do jogador inválido.", details: [{ field: "body.player_name", message: "nome inválido" }] },
          { status: 422 },
        ),
      ),
    );

    renderApp("/");
    const input = await screen.findByLabelText("Seu nome no plantão");
    await userEvent.type(input, "Alex");
    const startButtons = await screen.findAllByRole("button", { name: "Iniciar plantão" });
    await userEvent.click(startButtons[0]!);

    expect(await screen.findByRole("alert")).toHaveTextContent("Nome do jogador inválido.");
  });

  it("renderiza nome com HTML como texto puro e quebra nome longo", () => {
    const htmlName = "<img src=x onerror=alert(1)>";
    const { container } = render(
      <Transcript
        entries={[{ seq: 0, kind: "player", from: "player", text: "Testando." }]}
        playerName={htmlName}
      />,
    );
    expect(screen.getByText(htmlName)).toBeInTheDocument();
    expect(screen.getByText(htmlName)).toHaveClass("break-words");
    expect(container.querySelector("img")).toBeNull();
  });
});
