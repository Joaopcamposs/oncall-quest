// Moldura das páginas: caminho de volta, troca de tema e a coluna de leitura.
import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { applyTheme, currentTheme } from "../lib/theme";
import { strings } from "../strings";

const linkClass = "tap inline-flex items-center font-code text-sm text-accent hover:underline";

/** `back` aponta para a lista de missões; sem ele, para a home do site. */
export function Page({ children, back }: { children: ReactNode; back?: { to: string; label: string } }) {
  const [theme, setTheme] = useState(currentTheme);
  const next = theme === "dark" ? "light" : "dark";
  return (
    <div className="mx-auto max-w-3xl px-4 pb-16 pt-2 md:px-8 md:pt-6">
      <header className="mb-6 flex items-center justify-between gap-3">
        {back ? (
          <Link to={back.to} className={linkClass}>← {back.label}</Link>
        ) : (
          <a href="/" className={linkClass}>← {strings.allGames}</a>
        )}
        <button
          type="button"
          className="tap rounded-token border border-line px-3 py-1 font-code text-sm text-muted hover:text-fg"
          onClick={() => {
            applyTheme(next, true);
            setTheme(next);
          }}
        >
          {next === "light" ? strings.themeLight : strings.themeDark}
        </button>
      </header>
      <main>{children}</main>
    </div>
  );
}
