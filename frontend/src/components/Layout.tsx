import { Link, Outlet } from "react-router-dom";

export function Layout() {
  return (
    <div className="flex min-h-full flex-col bg-app text-fg">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-accent focus:text-on-accent focus:p-2">Pular para o conteúdo</a>
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex max-w-[110rem] items-center justify-between px-4 py-2.5">
          <Link to="/" className="flex items-center gap-2 font-black tracking-tight text-lg">
            <span aria-hidden>🚨</span> OnCall Quest
          </Link>
        </div>
      </header>
      <main id="main" className="flex-1">
        <Outlet />
      </main>
    </div>
  );
}
