// Bloco de código com realce Shiki, carregado sob demanda.
import { useEffect, useState } from "react";

const LANGS = ["python", "yaml", "sql", "json", "bash", "typescript", "javascript", "toml", "text", "java", "go", "csharp", "php"];

// Bundle enxuto: só as linguagens que os cenários usam (evita centenas de chunks do shiki completo).
let highlighterPromise: Promise<import("shiki/core").HighlighterCore> | null = null;
function getHighlighter() {
  highlighterPromise ??= Promise.all([
    import("shiki/core"),
    import("shiki/engine/javascript"),
    import("shiki/themes/github-dark-default.mjs"),
    import("shiki/themes/github-light-default.mjs"),
  ]).then(([core, engine, dark, light]) =>
    core.createHighlighterCore({
      themes: [dark.default, light.default],
      langs: [
        import("shiki/langs/python.mjs"),
        import("shiki/langs/yaml.mjs"),
        import("shiki/langs/sql.mjs"),
        import("shiki/langs/json.mjs"),
        import("shiki/langs/bash.mjs"),
        import("shiki/langs/typescript.mjs"),
        import("shiki/langs/javascript.mjs"),
        import("shiki/langs/toml.mjs"),
        import("shiki/langs/java.mjs"),
        import("shiki/langs/go.mjs"),
        import("shiki/langs/csharp.mjs"),
        import("shiki/langs/php.mjs"),
      ],
      engine: engine.createJavaScriptRegexEngine(),
    }),
  );
  return highlighterPromise;
}

/** Realce com Shiki (carregado sob demanda); enquanto isso mostra o texto puro com números de linha. */
export function CodeBlock({ code, language }: { code: string; language: string | null }) {
  const [html, setHtml] = useState<string | null>(null);
  const lang = language && LANGS.includes(language) ? language : "text";

  useEffect(() => {
    let cancelled = false;
    getHighlighter()
      .then((h) => h.codeToHtml(code, { lang, themes: { dark: "github-dark-default", light: "github-light-default" }, defaultColor: false }))
      .then((out) => !cancelled && setHtml(out))
      .catch(() => !cancelled && setHtml(null));
    return () => {
      cancelled = true;
    };
  }, [code, lang]);

  return (
    <div className="code-block rounded-token border border-line bg-surface overflow-hidden" data-testid="code-block">
      {html ? (
        <div dangerouslySetInnerHTML={{ __html: html }} />
      ) : (
        <pre tabIndex={0}>
          <code>
            {code.split("\n").map((line, i) => (
              <span className="line" key={i}>{line || " "}{"\n"}</span>
            ))}
          </code>
        </pre>
      )}
    </div>
  );
}
