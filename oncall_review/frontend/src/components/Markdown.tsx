// Renderizador seguro de Markdown (descrição e contexto do PR).
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

/** Bloco de Markdown formatado com as classes `.md` da marca. */
export function Markdown({ children }: { children: string }) {
  return (
    <div className="md text-sm text-fg">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{children}</ReactMarkdown>
    </div>
  );
}
