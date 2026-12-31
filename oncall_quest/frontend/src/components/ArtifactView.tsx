// Renderização de um artefato conforme o tipo (código, chat, log, markdown...).
import type { Artifact } from "../types";
import { Markdown } from "./Markdown";
import { CodeBlock } from "./CodeBlock";

/** Texto monoespaçado para log, stacktrace e diagrama. */
function Mono({ children }: { children: string }) {
  return (
    <pre tabIndex={0} className="font-code text-[0.82rem] leading-relaxed whitespace-pre-wrap break-words bg-surface-2 border border-line rounded-token p-3 overflow-x-auto">
      {children}
    </pre>
  );
}

/** Chat estilo Slack: cada linha "**Autor** 21:04: mensagem" vira uma bolha. */
function Chat({ content }: { content: string }) {
  const lines = content.split("\n").filter((l) => l.trim());
  const re = /^\*\*(.+?)\*\*\s*(\d{1,2}[:h]\d{2})?\s*:?\s*(.*)$/;
  return (
    <ul className="space-y-3" aria-label="Mensagens do chat">
      {lines.map((line, i) => {
        const m = re.exec(line);
        if (!m) return <li key={i} className="text-sm text-muted"><Markdown>{line}</Markdown></li>;
        const [, author = "", time, text = ""] = m;
        return (
          <li key={i} className="flex gap-3">
            <div aria-hidden className="h-9 w-9 shrink-0 rounded-token bg-accent text-on-accent grid place-items-center font-bold">
              {author.charAt(0).toUpperCase()}
            </div>
            <div className="min-w-0">
              <p className="text-sm">
                <span className="font-bold">{author}</span>{" "}
                {time && <span className="text-xs text-muted">{time}</span>}
              </p>
              <Markdown className="text-sm">{text}</Markdown>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

/** Escolhe o renderer pelo tipo do artefato. */
export function ArtifactView({ artifact }: { artifact: Artifact }) {
  switch (artifact.type) {
    case "code":
      return <CodeBlock code={artifact.content} language={artifact.language} />;
    case "config":
      return <CodeBlock code={artifact.content} language={artifact.language ?? "yaml"} />;
    case "chat":
      return <Chat content={artifact.content} />;
    case "log":
    case "stacktrace":
    case "diagram":
      return <Mono>{artifact.content}</Mono>;
    case "dashboard":
    case "note":
    default:
      return <Markdown>{artifact.content}</Markdown>;
  }
}
