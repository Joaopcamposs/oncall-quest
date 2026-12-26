// Cabeçalho fixo e enxuto do módulo com tema, link para a home e atalho do guia.
import { useState } from "react";
import { Link } from "react-router-dom";
import faviconUrl from "../brand/favicon.svg";
import { applyTheme, currentTheme, type Theme } from "../lib/theme";
import { strings } from "../strings";

interface AppHeaderProps {
  subtitle?: string;
  onOpenGlossary?: () => void;
  backTo?: string;
  backLabel?: string;
}

/** Barra superior comum às páginas do OnCall Arch. */
export function AppHeader({ subtitle, onOpenGlossary, backTo, backLabel }: AppHeaderProps) {
  const [theme, setTheme] = useState<Theme>(() => currentTheme());

  function toggleTheme() {
    const next: Theme = theme === "dark" ? "light" : "dark";
    applyTheme(next, true);
    setTheme(next);
  }

  return (
    <header className="border-b border-line bg-surface">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 px-3 py-2 sm:px-4">
        <div className="flex min-w-0 items-center gap-2.5">
          {backTo ? (
            <Link
              to={backTo}
              className="tap inline-flex items-center font-code text-xs text-accent hover:underline sm:text-sm"
            >
              ← {backLabel ?? strings.back}
            </Link>
          ) : (
            <a
              href="/"
              className="tap inline-flex items-center font-code text-xs text-accent hover:underline sm:text-sm"
            >
              ← {strings.allGames}
            </a>
          )}
          <span className="text-muted" aria-hidden="true">/</span>
          <Link to="/" className="flex min-w-0 items-center gap-2">
            <img src={faviconUrl} alt="" className="h-6 w-6 shrink-0" />
            <span className="truncate font-code text-sm font-bold text-fg">{strings.appName}</span>
          </Link>
          {subtitle && (
            <span className="hidden truncate text-xs text-muted md:inline">— {subtitle}</span>
          )}
        </div>

        <nav className="flex items-center gap-1 sm:gap-2">
          <Link
            to="/guide"
            className="tap inline-flex items-center rounded-token border border-line bg-surface-2 px-2.5 py-1.5 font-code text-xs text-fg hover:border-accent"
          >
            {strings.howItCalculates}
          </Link>
          {onOpenGlossary && (
            <button
              type="button"
              onClick={onOpenGlossary}
              className="tap inline-flex cursor-pointer items-center rounded-token border border-line bg-surface-2 px-2.5 py-1.5 font-code text-xs text-fg hover:border-accent"
            >
              {strings.glossary}
            </button>
          )}
          <button
            type="button"
            onClick={toggleTheme}
            className="tap inline-flex cursor-pointer items-center rounded-token border border-line bg-surface-2 px-2.5 py-1.5 font-code text-xs text-muted hover:border-accent hover:text-fg"
            aria-label={theme === "dark" ? strings.toggleThemeLight : strings.toggleThemeDark}
          >
            {theme === "dark" ? "Claro" : "Escuro"}
          </button>
        </nav>
      </div>
    </header>
  );
}
