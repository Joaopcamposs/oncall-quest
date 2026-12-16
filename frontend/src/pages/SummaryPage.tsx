import { Navigate, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { clearSession, loadSession } from "../lib/storage";
import { Button, Empty, ErrorBox, Loading } from "../components/Feedback";
import { GradeBadge } from "../components/ResultView";

export function SummaryPage() {
  const stored = loadSession();
  const navigate = useNavigate();
  const summary = useQuery({
    queryKey: ["summary", stored?.sessionId],
    queryFn: () => api.getSummary(stored!.sessionId),
    enabled: !!stored,
  });
  if (!stored) return <Navigate to="/" replace />;
  if (summary.isPending) return <Loading label="Calculando resultado final…" />;
  if (summary.isError) return <ErrorBox error={summary.error} onRetry={() => summary.refetch()} />;
  const s = summary.data;

  return (
    <div className="mx-auto max-w-3xl space-y-8 p-4 md:p-8">
      <header className="flex flex-col items-center gap-3 text-center">
        <p className="text-sm uppercase tracking-wider text-muted">Plantão encerrado</p>
        <GradeBadge grade={s.final_grade} />
        <h1 className="text-2xl font-bold">{s.total_score} / {s.total_max} pontos</h1>
      </header>

      <section aria-label="Por rodada">
        <h2 className="mb-3 text-lg font-bold">Por rodada</h2>
        {s.results.length === 0 ? (
          <Empty>Nenhuma rodada concluída.</Empty>
        ) : (
          <ol className="space-y-2">
            {s.results.map((r, i) => (
              <li key={r.round_id} className="flex items-center gap-4 rounded-token border border-line bg-surface p-3">
                <GradeBadge grade={r.grade} size="md" />
                <div className="flex-1">
                  <p className="font-semibold">Rodada {i + 1}{r.title ? `: ${r.title}` : ""}</p>
                  <p className="text-sm text-muted">{r.score} / {r.max} pontos</p>
                </div>
              </li>
            ))}
          </ol>
        )}
      </section>

      <div className="flex justify-center">
        <Button onClick={() => { clearSession(); navigate("/"); }}>Jogar de novo</Button>
      </div>
    </div>
  );
}
