// Testes da tela de resultado da rodada.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ResultView } from "./ResultView";
import type { RoundResult } from "../types";

const result: RoundResult = {
  round_id: "r01", score: 7, max: 10, grade: "B",
  criteria: [
    { id: "1", label: "Achou o pool", kind: "concept", points: 2, earned: 2, hit: true, feedback: "Boa!" },
    { id: "2", label: "Viu o código", kind: "evidence", points: 1, earned: 0, hit: false, feedback: "Abra o código." },
    { id: "3", label: "Culpou alguém", kind: "penalty", points: -1, earned: -1, hit: true, feedback: "Sem culpados." },
  ],
  explanation: "## O que aconteceu\n\ntexto",
  next_narrative: "Gancho **da próxima**",
  next_round_id: "r02",
};

describe("ResultView", () => {
  it("mostra nota, pontuação, critérios, explicação e gancho", async () => {
    const onNext = vi.fn();
    render(<ResultView result={result} onNext={onNext} />);
    expect(screen.getByLabelText("Nota B")).toBeInTheDocument();
    expect(screen.getByText("7 / 10 pontos")).toBeInTheDocument();
    expect(screen.getByText("✅")).toBeInTheDocument();
    expect(screen.getByText("❌")).toBeInTheDocument();
    expect(screen.getByText("⬜")).toBeInTheDocument();
    expect(screen.getByText("Boa!")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "O que aconteceu" })).toBeInTheDocument();
    expect(screen.getByText("da próxima")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Próxima rodada" }));
    expect(onNext).toHaveBeenCalled();
  });

  it("na última rodada o botão leva ao resumo", () => {
    render(<ResultView result={{ ...result, next_round_id: null, next_narrative: null }} onNext={() => {}} />);
    expect(screen.getByRole("button", { name: "Ver resumo final" })).toBeInTheDocument();
  });
});
