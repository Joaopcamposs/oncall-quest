// Realce de sintaxe enxuto com Shiki: carrega somente Python sob demanda.
import type { HighlighterCore, ThemedToken } from "shiki/core";

let highlighterPromise: Promise<HighlighterCore> | null = null;
const tokenCache = new Map<string, ThemedToken[][]>();

function getHighlighter(): Promise<HighlighterCore> {
  highlighterPromise ??= Promise.all([
    import("shiki/core"),
    import("shiki/engine/javascript"),
    import("shiki/themes/github-dark-default.mjs"),
    import("shiki/themes/github-light-default.mjs"),
    import("shiki/langs/python.mjs"),
  ]).then(([core, engine, dark, light, python]) =>
    core.createHighlighterCore({
      themes: [dark.default, light.default],
      langs: [python.default],
      engine: engine.createJavaScriptRegexEngine(),
    }),
  );
  return highlighterPromise;
}

/** Gera tokens Shiki por linha com variáveis CSS de tema escuro e claro. */
export async function highlightLines(
  code: string,
  language: string,
  cacheKey: string,
): Promise<ThemedToken[][]> {
  const cached = tokenCache.get(cacheKey);
  if (cached) return cached;

  const lang = language === "python" ? "python" : "text";
  if (lang === "text") return [];

  const highlighter = await getHighlighter();
  const result = highlighter.codeToTokens(code, {
    lang: "python",
    themes: {
      dark: "github-dark-default",
      light: "github-light-default",
    },
    defaultColor: false,
  });
  tokenCache.set(cacheKey, result.tokens);
  return result.tokens;
}

/** Extrai variáveis CSS do token Shiki (`--shiki-dark` / `--shiki-light`). */
export function tokenStyle(token: ThemedToken): Record<string, string> | undefined {
  return token.htmlStyle;
}
