// Moldura das páginas: cabeçalho com logo da marca, link para a home do site e troca de tema.
import { useState } from "react";
import { Link, Outlet } from "react-router-dom";
import logoDark from "../brand/logo.svg";
import logoLight from "../brand/logo-light.svg";
import { applyTheme, currentTheme, type Theme } from "../lib/theme";
import { strings } from "../strings";

/** Layout compartilhado entre as rotas internas do módulo. */
export function Layout() {
  const [theme, setTheme] = useState<Theme>(currentTheme);
  const next: Theme = theme === "dark" ? "light" : "dark";

  return (
    <div className="flex min-h-dvh flex-col bg-app text-fg">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded-token focus:bg-accent focus:px-3 focus:py-2 focus:font-code focus:text-xs focus:text-on-accent"
      >
        {strings.skipToContent}
      </a>
      <header className="z-30 h-(--header-h) border-b border-line bg-surface lg:sticky lg:top-0">
        <div className="mx-auto flex h-full max-w-[120rem] items-center justify-between gap-2 px-3 sm:px-4">
          <div className="flex min-w-0 items-center gap-3">
            <Link to="/" className="tap flex shrink-0 items-center gap-2 rounded-token" aria-label={strings.appName}>
              <img
                src={theme === "dark" ? logoDark : logoLight}
                alt="OnCall Quest"
                className="h-7 w-auto shrink-0 sm:h-8"
              />
            </Link>
            <span className="hidden truncate border-l border-line pl-3 font-code text-xs text-muted sm:inline">
              {strings.appName}
            </span>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <a
              href="/"
              className="tap hidden items-center rounded-token px-2 font-code text-xs text-muted hover:text-accent sm:inline-flex"
            >
              ← {strings.allGames}
            </a>
            <button
              type="button"
              onClick={() => {
                setTheme(next);
                applyTheme(next, true);
              }}
              className="tap shrink-0 rounded-token border border-line bg-surface-2 px-2.5 py-1.5 font-code text-xs hover:border-accent"
            >
              {next === "light" ? strings.themeToLight : strings.themeToDark}
            </button>
          </div>
        </div>
      </header>
      <main id="main" className="flex-1">
        <Outlet />
      </main>
    </div>
  );
}
