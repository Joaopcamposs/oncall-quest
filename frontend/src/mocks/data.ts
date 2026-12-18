// Cenários de exemplo (linear e em turnos/grafo) para o modo mock e os testes.
import type { Artifact, Ending, PublicAction, PublicProbe, Round, RoundResult, ScenarioDetail, ScenarioListItem, TranscriptEntry } from "../types";

export const mockScenarioList: ScenarioListItem[] = [
  {
    id: "natal-2026",
    title: "A Noite em que o Natal Quase Não Chegou",
    summary: "Sexta, 18 de dezembro, dia de maior volume do ano. O pool de conexões está esgotado e o Rafael quer respostas.",
    difficulty: "medio",
    estimated_minutes: 30,
    tags: ["postgres", "gke", "pubsub", "redis"],
    rounds_count: 2,
    stacks: [
      { id: "python", label: "Python · FastAPI" },
      { id: "java", label: "Java · Spring Boot" },
    ],
  },
  {
    id: "piloto-turnos",
    title: "Triagem em turnos (Piloto)",
    summary: "Rodada 1 em modo grafo: converse com o Rafael turno a turno, revele artefatos aos poucos e decida os próximos passos.",
    difficulty: "medio",
    estimated_minutes: 10,
    tags: ["postgres", "turnos"],
    rounds_count: 1,
    stacks: [
      { id: "python", label: "Python · FastAPI" },
      { id: "java", label: "Java · Spring Boot" },
    ],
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

export const mockScenarios: Record<string, ScenarioDetail> = {
  "natal-2026": mockScenario,
  "piloto-turnos": {
    ...mockScenarioList[1]!,
    characters: [{ id: "rafael", name: "Rafael", role: "CTO" }],
    glossary: mockScenario.glossary,
    rounds: [{ id: "g01", order: 1, title: "Triagem" }],
  },
};

const graphArtifacts: Record<string, Artifact> = {
  "g-dash-overview": {
    id: "g-dash-overview",
    type: "dashboard",
    title: "Visão geral (Cloud Monitoring)",
    language: null,
    content: `## Visão geral

| Métrica | Agora | Normal na sexta à noite |
|---|---|---|
| Requisições por segundo | 2.100 | 1.800 |
| Pods da API | 14 (subindo) | 6 |
| CPU do Cloud SQL | 38% | 40% |
| Conexões abertas no Cloud SQL | 478 / 500 | 150 |`,
  },
  "g-chat-slack": {
    id: "g-chat-slack",
    type: "chat",
    title: "#plantao",
    language: null,
    content: `**Suporte** 21:04: Vários clientes reclamando que a home não carrega.
**Rafael** 21:07: Quem está de plantão? Preciso de status em 10 min.`,
  },
  "g-stacktrace-sentry": {
    id: "g-stacktrace-sentry",
    type: "stacktrace",
    title: "Sentry: `QueuePool` limit",
    language: null,
    content: `sqlalchemy.exc.TimeoutError: QueuePool limit of size 10 overflow 10 reached, connection timed out, timeout 30.00
  File "app/routers/home.py", line 41, in home
    recomendados = await recomendacoes_para_voce(db, usuario)`,
  },
  "g-code-home": {
    id: "g-code-home",
    type: "code",
    title: "home.py",
    language: "python",
    content: `@router.get("/home")
async def home(db: AsyncSession, usuario: User):
    recomendados = await recomendacoes_para_voce(db, usuario)
    return {"recomendados": recomendados}`,
  },
  "g-config-db": {
    id: "g-config-db",
    type: "config",
    title: "Cloud SQL (`db.yaml`)",
    language: "yaml",
    content: `tier: db-custom-4-15360
settings:
  max_connections: 500`,
  },
};

export interface MockGraphNode {
  id: string;
  clock?: string;
  messages: Omit<TranscriptEntry, "seq" | "kind">[];
  revisit_messages?: Omit<TranscriptEntry, "seq" | "kind">[];
  reveal?: string[];
  timer_seconds?: number;
  timer_nudge?: string;
  ending?: Ending;
  actions: (PublicAction & {
    reveal?: string[];
    say?: string;
    goto?: string;
    routes?: { match?: string[]; requires_opened?: string[]; goto: string }[];
  })[];
}

const timeRequestPatterns = [
  "/\\bme d(?:a|e)\\b/",
  "/\\bpreciso de\\b/",
  "/\\bsegur[ae]\\b/",
  "/(?<!\\bnao )\\baguent[ae]\\b/",
  "/(?<!\\bnao )\\besper[ae]\\b/",
  "um instante",
  "um momento",
  "minutinho",
  "/\\b\\d+ ?(?:s|seg|segundos?|min|minutos?|h|horas?)\\b/",
  "/\\b(?:um|uma|dois|duas|tres|quatro|cinco|dez|quinze|vinte|trinta|meio|meia) (?:segundos?|seg|minutos?|min|horas?)\\b/",
];

export const mockGraphNodes: Record<string, MockGraphNode> = {
  "n-alerta": {
    id: "n-alerta",
    clock: "21h07",
    reveal: ["g-dash-overview", "g-chat-slack"],
    messages: [
      { from: "pagerduty", text: "CRÍTICO: 18% de 5xx na API (`/home` p99 em 9,4 s)." },
      { from: "rafael", text: "Preciso de um status em uns 10 minutos. O que está acontecendo?" },
    ],
    revisit_messages: [{ from: "rafael", text: "E então, o que descobriu?" }],
    actions: [
      { id: "a-sentry", kind: "investigate", label: "Abrir o Sentry", prompt: null, max_chars: null, reveal: ["g-stacktrace-sentry", "g-code-home"] },
      { id: "a-banco", kind: "investigate", label: "Olhar config do banco", prompt: null, max_chars: null, reveal: ["g-config-db"] },
      {
        id: "a-status",
        kind: "reply",
        label: "Responder ao Rafael",
        prompt: "O que você diz ao Rafael?",
        max_chars: 800,
        routes: [
          { match: ["max_connections", "max connections"], goto: "n-alt-maxconn" },
          { match: ["pool", "conex", "queuepool", "timeout"], requires_opened: ["g-stacktrace-sentry"], goto: "n-fim-bom" },
          { match: timeRequestPatterns, goto: "n-investigando" },
          { goto: "n-cobra-evidencia" },
        ],
      },
    ],
  },
  "n-investigando": {
    id: "n-investigando",
    clock: "21h09",
    timer_seconds: 120,
    timer_nudge: "E aí, alguma novidade? O comercial está cobrando.",
    messages: [{ from: "rafael", text: "Fechado, tô aqui na linha. Me avisa assim que tiver a causa." }],
    revisit_messages: [{ from: "rafael", text: "Continuo aguardando o status." }],
    actions: [
      { id: "a-sentry", kind: "investigate", label: "Abrir o Sentry", prompt: null, max_chars: null, reveal: ["g-stacktrace-sentry", "g-code-home"] },
      { id: "a-banco", kind: "investigate", label: "Olhar config do banco", prompt: null, max_chars: null, reveal: ["g-config-db"] },
      {
        id: "a-status",
        kind: "reply",
        label: "Responder ao Rafael",
        prompt: "O que você diz ao Rafael?",
        max_chars: 800,
        routes: [
          { match: ["max_connections", "max connections"], goto: "n-alt-maxconn" },
          { match: ["pool", "conex", "queuepool", "timeout"], requires_opened: ["g-stacktrace-sentry"], goto: "n-fim-bom" },
          { match: timeRequestPatterns, goto: "n-investigando" },
          { goto: "n-cobra-evidencia" },
        ],
      },
    ],
  },
  "n-cobra-evidencia": {
    id: "n-cobra-evidencia",
    clock: "21h10",
    messages: [{ from: "rafael", text: "Isso ainda está vago. Você já abriu o Sentry para confirmar o erro?" }],
    revisit_messages: [{ from: "rafael", text: "Preciso da evidência concreta do Sentry." }],
    actions: [
      { id: "a-sentry", kind: "investigate", label: "Abrir o Sentry", prompt: null, max_chars: null, reveal: ["g-stacktrace-sentry", "g-code-home"] },
      { id: "a-banco", kind: "investigate", label: "Olhar config do banco", prompt: null, max_chars: null, reveal: ["g-config-db"] },
      {
        id: "a-status",
        kind: "reply",
        label: "Responder ao Rafael",
        prompt: "O que você diz ao Rafael?",
        max_chars: 800,
        routes: [
          { match: ["max_connections", "max connections"], goto: "n-alt-maxconn" },
          { match: ["pool", "conex", "queuepool", "timeout"], requires_opened: ["g-stacktrace-sentry"], goto: "n-fim-bom" },
          { match: timeRequestPatterns, goto: "n-investigando" },
          { goto: "n-cobra-evidencia" },
        ],
      },
    ],
  },
  "n-fim-bom": {
    id: "n-fim-bom",
    clock: "21h11",
    ending: "good",
    messages: [{ from: "rafael", text: "Faz total sentido. Vamos segurar o HPA e atacar o pool." }],
    actions: [],
  },
  "n-alt-maxconn": {
    id: "n-alt-maxconn",
    clock: "21h11",
    ending: "bad",
    messages: [{ from: "rafael", text: "Subimos o max_connections e o Cloud SQL reiniciou. Ficamos 90 s fora do ar!" }],
    actions: [],
  },
};

export const mockGraphProbe: PublicProbe = {
  criterion_id: "c-pool",
  question: "Além do timeout no Sentry, o que exatamente está esgotando?",
};

export function buildGraphOutcome(ending: Ending, opened: Set<string>, hitPool?: boolean): RoundResult {
  const hitEvidence = opened.has("g-stacktrace-sentry");
  const isBad = ending === "bad";
  const poolOk = hitPool ?? !isBad;
  const criteria: RoundResult["criteria"] = [
    {
      id: "c-pool",
      label: "Identificou esgotamento do pool de conexões",
      kind: "concept",
      points: 2,
      earned: poolOk ? 2 : 0,
      hit: poolOk,
      partial: false,
      feedback: isBad ? "Aumentar max_connections derrubou o banco." : "Isso: o QueuePool está estourado.",
    },
    {
      id: "e-opened",
      label: "Abriu o Sentry antes de concluir",
      kind: "evidence",
      points: 1,
      earned: hitEvidence ? 1 : 0,
      hit: hitEvidence,
      partial: false,
      feedback: hitEvidence ? "Boa: investigou o stacktrace antes de responder." : "Abra o Sentry antes de concluir.",
    },
    {
      id: "p-maxconn",
      label: "Mandou aumentar `max_connections` e derrubou o banco",
      kind: "penalty",
      points: -2,
      earned: isBad ? -2 : 0,
      hit: isBad,
      partial: false,
      feedback: "Alterar max_connections reinicia o Cloud SQL e piora a fila.",
    },
  ];
  const score = Math.max(0, criteria.reduce((acc, c) => acc + c.earned, 0));
  const max = 3;
  const pct = score / max;
  return {
    round_id: "g01",
    score,
    max,
    grade: pct >= 0.9 ? "S" : pct >= 0.75 ? "A" : pct >= 0.55 ? "B" : "C",
    ending,
    criteria,
    explanation: isBad
      ? "## O banco reiniciou\n\nSubir `max_connections` no Cloud SQL força restart da instância e abre espaço para ainda mais conexões ociosas."
      : "## Diagnóstico certeiro\n\nO pool de conexões por worker multiplicado pelos pods do HPA esgotou as 500 conexões do Cloud SQL.",
    next_narrative: null,
    next_round_id: null,
  };
}

export function getGraphArtifact(id: string): Artifact | undefined {
  return graphArtifacts[id];
}

export const mockRounds: Record<string, Round> = {
  r01: {
    id: "r01",
    order: 1,
    title: "Triagem",
    clock: "21h07",
    mode: "linear",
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
    mode: "linear",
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
  g01: {
    id: "g01",
    order: 1,
    title: "Triagem",
    clock: "21h07",
    mode: "graph",
    narrative: `🚨 **Alerta crítico**: 18% de erros 5xx e p99 da \`/home\` em 9,4 s. Conduza o plantão turno a turno.`,
    artifacts: [],
    questions: [],
  },
};
