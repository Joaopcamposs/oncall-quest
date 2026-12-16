// Testes do painel de investigação, incluindo contagem de artefatos abertos por rodada.
import { render, screen } from "@testing-library/react";
import { vi } from "vitest";
import { InvestigationPanel } from "./InvestigationPanel";
import type { Artifact } from "../types";

const artifacts: Artifact[] = [
  { id: "r2-a1", type: "log", title: "Log da API", language: null, content: "ok" },
  { id: "r2-a2", type: "note", title: "Nota do plantão", language: null, content: "ok" },
];

describe("InvestigationPanel", () => {
  it("conta apenas os artefatos abertos que pertencem à lista atual", () => {
    const opened = new Set(["r1-a1", "r1-a2", "r1-a3", "r2-a1"]);
    render(<InvestigationPanel artifacts={artifacts} opened={opened} onOpen={vi.fn()} />);
    expect(screen.getByText("1 de 2 artefatos abertos")).toBeInTheDocument();
  });
});
