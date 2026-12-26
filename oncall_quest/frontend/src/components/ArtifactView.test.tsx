// Testes dos renderers de artefato, incluindo o escape de HTML vindo da API.
import { render, screen, waitFor } from "@testing-library/react";
import { ArtifactView } from "./ArtifactView";
import { CodeBlock } from "./CodeBlock";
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

describe("conteúdo da API entra escapado", () => {
  it("não renderiza HTML cru do markdown (script, img com onerror, iframe)", () => {
    const evil = 'oi <script>window.__pwn = 1</script><img src=x onerror="window.__pwn = 2"><iframe src="https://exemplo.test"></iframe> fim';
    const { container } = render(<ArtifactView artifact={{ ...base, type: "note", content: evil }} />);
    expect(container.querySelector("script, img, iframe")).toBeNull();
    expect(container).toHaveTextContent("<script>");
    expect((window as unknown as { __pwn?: number }).__pwn).toBeUndefined();
  });

  it("não deixa links javascript: virarem href", () => {
    render(<ArtifactView artifact={{ ...base, type: "note", content: "[clique](javascript:alert(1))" }} />);
    expect(screen.getByText("clique").closest("a")?.getAttribute("href") ?? "").not.toMatch(/^javascript:/i);
  });
});

describe("CodeBlock com novas linguagens", () => {
  it.each([
    ["java", "public class Main {}"],
    ["go", "func main() {}"],
    ["csharp", "public class Program {}"],
    ["php", "<?php echo 1;"],
  ])("realça %s com Shiki sem cair em text", async (language, code) => {
    const { container } = render(<CodeBlock code={code} language={language} />);
    await waitFor(() => {
      expect(container.querySelector("pre.shiki")).toBeInTheDocument();
    });
    // Shiki aplica spans coloridos aos tokens quando a linguagem é carregada (em "text" não há tokens de sintaxe).
    const coloredTokens = container.querySelectorAll("pre.shiki code .line span[style]");
    expect(coloredTokens.length).toBeGreaterThan(1);
  });
});
