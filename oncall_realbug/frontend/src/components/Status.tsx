// Carregando e erro, com o botão de tentar de novo.
import { ApiError } from "../api/client";
import { strings } from "../strings";

/** Texto enquanto a resposta não chega. */
export function Loading() {
  return <p role="status" className="text-muted">{strings.loading}</p>;
}

/** Falha ao carregar; 404 é missão que não existe. */
export function LoadError({ error, retry }: { error: Error; retry: () => void }) {
  if (error instanceof ApiError && error.status === 404) return <p role="alert">{strings.missionNotFound}</p>;
  return (
    <div role="alert">
      <p>{strings.serverError}</p>
      <button type="button" onClick={retry} className="tap mt-3 rounded-token bg-accent px-4 py-2 font-code text-on-accent">
        {strings.retry}
      </button>
    </div>
  );
}
