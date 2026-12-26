// Tela inicial do módulo.
import { strings } from "../strings";

/** Rota `/`. */
export function HomePage() {
  return (
    <main className="mx-auto max-w-4xl p-4 md:p-8">
      <a href="/" className="tap mb-4 inline-flex items-center font-code text-sm text-accent hover:underline">← {strings.allGames}</a>
      <h1 className="text-3xl font-black">{strings.title}</h1>
      <p className="mt-2 text-muted">{strings.intro}</p>
    </main>
  );
}
