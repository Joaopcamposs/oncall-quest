// Moldura das páginas: cabeçalho com logo (variante por tema), alternância de tema e conteúdo.
import { useState } from "react";
import { Link, Outlet } from "react-router-dom";
import logoDark from "../brand/logo.svg";
import logoLight from "../brand/logo-light.svg";
import { applyTheme, currentTheme, type Theme } from "../lib/theme";
import { TimerToggle } from "./TimerToggle";

/** Layout das rotas: logo para fundo escuro no tema escuro e `logo-light` no claro. */
export function Layout() {
  const [theme, setTheme] = useState<Theme>(currentTheme);
  const next: Theme = theme === "dark" ? "light" : "dark";

  return (
    <div className="flex min-h-full flex-col bg-app text-fg">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-accent focus:text-on-accent focus:p-2">Pular para o conteúdo</a>
      <header className="h-(--header-h) border-b border-line bg-surface">
        <div className="mx-auto flex h-full max-w-[110rem] items-center justify-between gap-3 px-4">
          <Link to="/" className="tap flex min-w-0 items-center gap-3 rounded-token">
            <img src={theme === "dark" ? logoDark : logoLight} alt="OnCall Quest" className="h-8 w-auto shrink-0" />
            <span className="hidden font-code text-xs text-muted sm:inline">Plantão Dev Game</span>
          </Link>
          <div className="flex shrink-0 items-center gap-2">
            <TimerToggle />
            <button
              type="button"
              onClick={() => { setTheme(next); applyTheme(next, true); }}
              className="tap shrink-0 rounded-token border border-line bg-surface-2 px-3 py-1.5 font-code text-xs hover:border-accent"
            >
              {next === "light" ? "Tema claro" : "Tema escuro"}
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
