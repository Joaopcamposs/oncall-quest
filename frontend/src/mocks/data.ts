// Cenário de exemplo (2 rodadas, 8 artefatos) para o modo mock e os testes.
import type { Round, ScenarioDetail, ScenarioListItem } from "../types";

export const mockScenarioList: ScenarioListItem[] = [
  {
    id: "natal-2026",
    title: "A Noite em que o Natal Quase Não Chegou",
    summary: "Sexta, 18 de dezembro, dia de maior volume do ano. O pool de conexões está esgotado e o Rafael quer respostas.",
    difficulty: "medio",
    estimated_minutes: 30,
    tags: ["python", "fastapi", "postgres", "gke", "pubsub", "redis"],
    rounds_count: 2,
  },
];

export const mockScenario: ScenarioDetail = {
  ...mockScenarioList[0]!,
  characters: [{ id: "rafael", name: "Rafael", role: "CTO" }],
  glossary: [
    { term: "Pod", definition: "Menor unidade de execução no Kubernetes: um ou mais containers rodando juntos." },
    { term: "HPA", definition: "Horizontal Pod Autoscaler: aumenta ou diminui o número de pods conforme uma métrica (ex.: CPU)." },
    { term: "Pool de conexões", definition: "Conjunto de conexões com o banco reaproveitadas entre requisições." },
    { term: "Pub/Sub", definition: "Serviço de mensageria do Google Cloud, com entrega at-least-once." },
    { term: "Ack deadline", definition: "Prazo para o consumidor confirmar (ack) uma mensagem antes de ela ser reentregue." },
  ],
  rounds: [
    { id: "r01", order: 1, title: "Triagem" },
    { id: "r02", order: 2, title: "Estancar o sangramento" },
  ],
};

export const mockRounds: Record<string, Round> = {
  r01: {
    id: "r01",
    order: 1,
    title: "Triagem",
    clock: "21h07",
    narrative: `🚨 **Alerta crítico**: 18% de erros 5xx e p99 da \`/home\` em 9,4 s.

Rafael entra na call: *"Preciso de um status em 10 minutos. O que está acontecendo?"*

Investigue os artefatos ao lado antes de responder.`,
    artifacts: [
      {
        id: "dash-overview",
        type: "dashboard",
        title: "Visão geral (Cloud Monitoring)",
        language: null,
        content: `## Visão geral

| Métrica | Agora | Normal na sexta à noite |
|---|---|---|
| Requisições por segundo | 2.100 | 1.800 |
| Pods da API | 14 (subindo) | 6 |
| CPU média dos pods da API | 52% | 45% |
| CPU do Cloud SQL | 38% | 40% |
| Conexões abertas no Cloud SQL | 478 / 500 | 150 |
| Hit rate do Redis | 61% | 93% |`,
      },
      {
        id: "stacktrace-sentry",
        type: "stacktrace",
        title: "Sentry: `QueuePool` limit",
        language: null,
        content: `sqlalchemy.exc.TimeoutError: QueuePool limit of size 10 overflow 10 reached, connection timed out, timeout 30.00
  File "app/routers/home.py", line 41, in home
    recomendados = await recomendacoes_para_voce(db, usuario)
  File "app/services/recomendacoes.py", line 27, in recomendacoes_para_voce
    nota = await db.scalar(select(func.avg(Avaliacao.nota)).where(Avaliacao.restaurante_id == r.id))

11.300 eventos · primeiro em 18h47`,
      },
      {
        id: "code-recomendacoes",
        type: "code",
        title: "recomendacoes.py",
        language: "python",
        content: `async def recomendacoes_para_voce(db, usuario):
    restaurantes = await db.scalars(select(Restaurante).limit(40))
    resultado = []
    for r in restaurantes:
        nota = await db.scalar(select(func.avg(Avaliacao.nota)).where(Avaliacao.restaurante_id == r.id))
        pedidos = await db.scalar(select(func.count()).where(Pedido.usuario_id == usuario.id, Pedido.restaurante_id == r.id))
        resultado.append(score(r, nota, pedidos))
    return sorted(resultado, key=lambda x: x.score, reverse=True)[:10]`,
      },
      {
        id: "log-api",
        type: "log",
        title: "Logs da API (amostra)",
        language: null,
        content: `2026-12-18T21:06:58Z WARNING pydantic: class-based config is deprecated
2026-12-18T21:07:01Z ERROR  QueuePool limit of size 10 overflow 10 reached
2026-12-18T21:07:02Z ERROR  connection timeout GET /home 30012ms
2026-12-18T21:07:03Z INFO   GET /restaurantes/42/imagem 404`,
      },
      {
        id: "chat-slack",
        type: "chat",
        title: "#plantao",
        language: null,
        content: `**Suporte** 21:04: Pessoal, vários clientes reclamando que a home não carrega.
**Suporte** 21:06: E dois clientes disseram que receberam *duas notificações* do mesmo pedido, estranho.
**Rafael** 21:07: Quem está de plantão? Preciso de status em 10 min, o comercial está em cima de mim.`,
      },
      {
        id: "config-hpa",
        type: "config",
        title: "HPA da API",
        language: "yaml",
        content: `apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
spec:
  minReplicas: 6
  maxReplicas: 30
  metrics:
    - type: Resource
      resource: { name: cpu, target: { type: Utilization, averageUtilization: 60 } }`,
      },
    ],
    questions: [
      { id: "q1", prompt: "O que você olha primeiro, e por quê?", max_chars: 1500 },
      { id: "q2", prompt: "Qual é a sua hipótese sobre o que está acontecendo?", max_chars: 1500 },
      { id: "q3", prompt: "O que você responde ao Rafael agora, na call?", max_chars: 1000 },
    ],
  },
  r02: {
    id: "r02",
    order: 2,
    title: "Estancar o sangramento",
    clock: "21h11",
    narrative: `5xx subiu para **26%**, conexões em 496/500, 3 clientes cobrados em dobro.

Rafael: *"Posso mandar reverter? E o comercial pergunta se pausamos a campanha de Natal. Tenho 5 minutos."*`,
    artifacts: [
      {
        id: "runbook",
        type: "note",
        title: "Runbook de rollback",
        language: null,
        content: `## Rollback

- Feature flag disponível: \`home_pra_voce\`
- Não houve migration neste deploy.
- Rollback completo leva ~6 min (rolling update).`,
      },
      {
        id: "diagram-arch",
        type: "diagram",
        title: "Arquitetura",
        language: null,
        content: `Cliente → Load Balancer → API (GKE, 4 workers/pod)
                          ├─→ Cloud SQL (max_connections=500)
                          ├─→ Redis (cache)
                          └─→ Pub/Sub → Workers → Gateway de pagamento`,
      },
    ],
    questions: [
      { id: "q1", prompt: "O que você faz agora para estancar o problema?", max_chars: 1500 },
      { id: "q2", prompt: "Concorda em reverter a versão? Por quê?", max_chars: 1500 },
    ],
  },
};
