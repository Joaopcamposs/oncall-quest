import { render, screen } from "@testing-library/react";
import { ArtifactView } from "./ArtifactView";
import type { Artifact } from "../types";

const base: Artifact = { id: "a", type: "note", title: "t", language: null, content: "" };

describe("ArtifactView", () => {
  it("renderiza dashboard com tabela markdown", () => {
    render(<ArtifactView artifact={{ ...base, type: "dashboard", content: "| Métrica | Agora |\n|---|---|\n| Pods | 14 |" }} />);
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "14" })).toBeInTheDocument();
  });

  it("renderiza chat como mensagens com autor e horário", () => {
    render(<ArtifactView artifact={{ ...base, type: "chat", content: "**Suporte** 21:04: A home não carrega\n**Rafael** 21:07: Status?" }} />);
    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(screen.getByText("Suporte")).toBeInTheDocument();
    expect(screen.getByText("21:04")).toBeInTheDocument();
    expect(screen.getByText("A home não carrega")).toBeInTheDocument();
  });

  it("renderiza log e stacktrace em bloco monoespaçado", () => {
    const { container } = render(<ArtifactView artifact={{ ...base, type: "stacktrace", content: "Traceback\n  File x" }} />);
    expect(container.querySelector("pre")).toHaveTextContent("Traceback");
  });

  it("renderiza código com números de linha (linhas separadas)", () => {
    const { container } = render(<ArtifactView artifact={{ ...base, type: "code", language: "python", content: "a = 1\nb = 2" }} />);
    expect(screen.getByTestId("code-block")).toBeInTheDocument();
    expect(container.querySelectorAll(".line").length).toBe(2);
  });
});
