// Renderiza markdown vindo da API. HTML cru NÃO é interpretado (sem rehype-raw): vira texto escapado.
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

/** Markdown (com tabelas GFM) já escapado: conteúdo da API nunca vira HTML. */
export function Markdown({ children, className = "" }: { children: string; className?: string }) {
  return (
    <div className={`md ${className}`}>
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{children}</ReactMarkdown>
    </div>
  );
}

/** Markdown em linha (código, ênfase) para títulos e rótulos; mesma regra: HTML cru vira texto. */
export function InlineMarkdown({ children }: { children: string }) {
  return (
    <span className="md-inline">
      <ReactMarkdown allowedElements={["p", "code", "em", "strong"]} unwrapDisallowed components={{ p: ({ children: c }) => <>{c}</> }}>
        {children}
      </ReactMarkdown>
    </span>
  );
}
