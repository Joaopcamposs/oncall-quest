// Testes da tela de resultado da rodada.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ResultView } from "./ResultView";
import type { RoundResult } from "../types";

const result: RoundResult = {
  round_id: "r01", score: 7, max: 10, grade: "B",
  criteria: [
    { id: "1", label: "Achou o pool", kind: "concept", points: 2, earned: 2, hit: true, partial: false, feedback: "Boa!" },
    { id: "2", label: "Viu o código", kind: "evidence", points: 1, earned: 0, hit: false, partial: false, feedback: "Abra o código." },
    { id: "3", label: "Culpou alguém", kind: "penalty", points: -1, earned: -1, hit: true, partial: false, feedback: "Sem culpados." },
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

  it("lista só as penalidades sofridas; as evitadas viram uma linha positiva", () => {
    const avoided = { id: "4", label: "Chutou sem evidência", kind: "penalty" as const, points: -1, earned: 0, hit: false, partial: false, feedback: "ok" };
    render(<ResultView result={{ ...result, criteria: [...result.criteria, avoided] }} onNext={() => {}} />);
    const suffered = screen.getByRole("region", { name: "Penalidades" });
    expect(suffered).toHaveTextContent("Culpou alguém");
    expect(suffered).not.toHaveTextContent("Chutou sem evidência");
    expect(suffered).toHaveTextContent("-1");
    expect(screen.getByText(/Sem penalidade: Chutou sem evidência/)).toBeInTheDocument();
    expect(screen.queryByText("0/-1")).not.toBeInTheDocument();
  });

  it("sem penalidade sofrida não mostra a seção", () => {
    const only = result.criteria.filter((c) => c.kind !== "penalty");
    render(<ResultView result={{ ...result, criteria: only }} onNext={() => {}} />);
    expect(screen.queryByRole("region", { name: "Penalidades" })).not.toBeInTheDocument();
  });

  it("na última rodada o botão leva ao resumo", () => {
    render(<ResultView result={{ ...result, next_round_id: null, next_narrative: null }} onNext={() => {}} />);
    expect(screen.getByRole("button", { name: "Ver resumo final" })).toBeInTheDocument();
  });

  it("mostra o selo do desfecho conforme ending (good, medium, bad)", () => {
    const { rerender } = render(<ResultView result={{ ...result, ending: "good" }} onNext={() => {}} />);
    expect(screen.getByText("Desfecho bom")).toHaveClass("text-ok");

    rerender(<ResultView result={{ ...result, ending: "medium" }} onNext={() => {}} />);
    expect(screen.getByText("Desfecho médio")).toHaveClass("text-warn");

    rerender(<ResultView result={{ ...result, ending: "bad" }} onNext={() => {}} />);
    expect(screen.getByText("Desfecho ruim")).toHaveClass("text-danger");
  });

  it("sai da tela sem quebrar mesmo quando window.scrollTo devolve uma Promise (Chrome recente)", () => {
    // Regressão: o efeito retornava o valor de scrollTo, e o React o tomava por função de limpeza ("l is not a function").
    const scrollTo = vi.spyOn(window, "scrollTo").mockImplementation((() => Promise.resolve()) as unknown as typeof window.scrollTo);
    const errors = vi.spyOn(console, "error").mockImplementation(() => {});
    const { unmount } = render(<ResultView result={result} onNext={() => {}} />);
    expect(scrollTo).toHaveBeenCalledWith(0, 0);
    expect(() => unmount()).not.toThrow();
    expect(errors).not.toHaveBeenCalled();
    scrollTo.mockRestore();
    errors.mockRestore();
  });

  it("mostra acertou (interpretado) com citação quando source é llm", () => {
    const llmResult: RoundResult = {
      ...result,
      judge: "ok",
      criteria: [
        {
          id: "1",
          label: "Achou o pool",
          kind: "concept",
          points: 2,
          earned: 2,
          hit: true,
          partial: false,
          feedback: "Boa!",
          source: "llm",
          quote: "esta sobrecarregando o pool de conexoes",
        },
      ],
    };
    render(<ResultView result={llmResult} onNext={() => {}} />);
    expect(screen.getByText("acertou (interpretado)")).toBeInTheDocument();
    expect(screen.getByText(/“esta sobrecarregando o pool de conexoes”/)).toBeInTheDocument();
  });

  it("mostra parcial (interpretado) com citação, metade dos pontos e tom intermediário", () => {
    const partialResult: RoundResult = {
      ...result,
      score: 1,
      max: 2,
      judge: "ok",
      criteria: [
        {
          id: "c-math",
          label: "Fez a conta completa",
          kind: "concept",
          points: 2,
          earned: 1,
          hit: false,
          partial: true,
          feedback: "Faltou multiplicar pelos workers.",
          source: "llm",
          quote: "14 pods com 20 conexoes da 280",
        },
      ],
    };
    const { container } = render(<ResultView result={partialResult} onNext={() => {}} />);
    expect(screen.getByText("parcial (interpretado)")).toBeInTheDocument();
    expect(screen.getByText(/“14 pods com 20 conexoes da 280”/)).toBeInTheDocument();
    expect(screen.getByText("1/2")).toBeInTheDocument();
    expect(container.querySelector("li")).toHaveClass("border-warn", "bg-warn-soft");
  });

  it("mostra aviso quando judge é failed", () => {
    render(<ResultView result={{ ...result, judge: "failed" }} onNext={() => {}} />);
    expect(screen.getByText(/nota sem interpretação do LLM/i)).toBeInTheDocument();
  });

  it("mostra mensagem padrão quando critério de evidência perdido vem sem feedback e omite parágrafo vazio", () => {
    const emptyFeedbackResult: RoundResult = {
      ...result,
      criteria: [
        { id: "e1", label: "Abriu o Sentry", kind: "evidence", points: 1, earned: 0, hit: false, partial: false, feedback: "" },
        { id: "c1", label: "Explicou a causa", kind: "concept", points: 2, earned: 0, hit: false, partial: false, feedback: "   " },
      ],
    };
    const { container } = render(<ResultView result={emptyFeedbackResult} onNext={() => {}} />);
    expect(screen.getByText("Você não abriu as telas que sustentam essa conclusão.")).toBeInTheDocument();
    const items = container.querySelectorAll("section[aria-label='Critérios'] li");
    expect(items[1]!.querySelectorAll("p")).toHaveLength(1);
  });
});
