// Texto das missões em Markdown (sem HTML embutido, que o react-markdown ignora).
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

/** Bloco de Markdown com o estilo do módulo. */
export function Markdown({ children }: { children: string }) {
  return (
    <div className="md">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{children}</ReactMarkdown>
    </div>
  );
}

/** Frase curta com `código` em linha, sem virar parágrafo. */
export function InlineMarkdown({ children }: { children: string }) {
  return (
    <span className="md-inline">
      <ReactMarkdown components={{ p: ({ children: inner }) => <>{inner}</> }}>{children}</ReactMarkdown>
    </span>
  );
}
