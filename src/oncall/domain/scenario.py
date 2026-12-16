"""Modelos do conteúdo de um cenário: o que vem dos YAMLs em `scenarios/` (ver docs/CONTRACT.md)."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Difficulty(StrEnum):
    """Dificuldade do cenário; os valores são os escritos no YAML."""

    EASY = "facil"
    MEDIUM = "medio"
    HARD = "dificil"


class ArtifactType(StrEnum):
    """Tipo de artefato que o jogador pode abrir."""

    DASHBOARD = "dashboard"
    CODE = "code"
    STACKTRACE = "stacktrace"
    LOG = "log"
    CHAT = "chat"
    CONFIG = "config"
    DIAGRAM = "diagram"
    NOTE = "note"


class CriterionKind(StrEnum):
    """Como um critério da rubrica pontua."""

    CONCEPT = "concept"
    EVIDENCE = "evidence"
    PENALTY = "penalty"


class GoldenLabel(StrEnum):
    """Qualidade esperada de uma resposta de referência."""

    GOOD = "good"
    MEDIUM = "medium"
    BAD = "bad"


class RoundMode(StrEnum):
    """Formato da rodada: formulário único (`linear`) ou turnos em grafo (`graph`)."""

    LINEAR = "linear"
    GRAPH = "graph"


class ActionKind(StrEnum):
    """Tipo de ação disponível num nó do grafo."""

    INVESTIGATE = "investigate"
    CHOICE = "choice"
    REPLY = "reply"


class Ending(StrEnum):
    """Desfecho alcançado ao terminar uma rodada em grafo."""

    GOOD = "good"
    MEDIUM = "medium"
    BAD = "bad"


class StrictModel(BaseModel):
    """Base dos modelos de conteúdo: campo desconhecido no YAML é erro, não é ignorado."""

    model_config = ConfigDict(extra="forbid")


class Character(StrictModel):
    """Personagem da história."""

    id: str
    name: str
    role: str


class GlossaryItem(StrictModel):
    """Termo de infraestrutura explicado para quem é de backend."""

    term: str
    definition: str


class ScenarioMeta(StrictModel):
    """Metadados do cenário (`scenario.yaml`)."""

    id: str
    title: str
    summary: str
    difficulty: Difficulty
    estimated_minutes: int
    tags: list[str] = Field(default_factory=list)
    characters: list[Character] = Field(default_factory=list)
    glossary: list[GlossaryItem] = Field(default_factory=list)


class Artifact(StrictModel):
    """Algo que o jogador pode abrir durante a rodada."""

    id: str
    type: ArtifactType
    title: str
    language: str | None = None
    content: str
    red_herring: bool = False


class Question(StrictModel):
    """Pergunta da rodada, com limite de tamanho da resposta."""

    id: str
    prompt: str
    max_chars: int = 1500


class Criterion(StrictModel):
    """Critério da rubrica: o que procurar nas respostas e quantos pontos vale."""

    id: str
    question_id: str | None = None  # "*" ou None: procura em todas as respostas (linear)
    action_id: str | None = None  # "*" ou None: procura em todas as falas (grafo)
    label: str
    kind: CriterionKind
    points: float
    match: list[list[str]] = Field(default_factory=list)
    requires_artifacts_opened: list[str] = Field(default_factory=list)
    requires_nodes_visited: list[str] = Field(default_factory=list)
    feedback_hit: str = ""
    feedback_miss: str = ""


class Outcome(StrictModel):
    """O que realmente aconteceu, mostrado depois da resposta."""

    explanation: str
    next_narrative: str | None = None


class NodeMessage(StrictModel):
    """Mensagem exibida ao jogador ao entrar ou revisitar um nó do grafo."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    sender: str = Field(alias="from")
    text: str


class Route(StrictModel):
    """Transição condicional de uma ação `reply`."""

    match: list[list[str]] = Field(default_factory=list)
    opened: list[str] = Field(default_factory=list)
    visited: list[str] = Field(default_factory=list)
    goto: str


class Action(StrictModel):
    """Ação que o jogador pode tomar num nó do grafo."""

    id: str
    kind: ActionKind
    label: str
    reveal: list[str] = Field(default_factory=list)
    goto: str | None = None
    say: str | None = None
    timer_seconds: int | None = None
    to: str | None = None
    prompt: str | None = None
    max_chars: int = 800
    routes: list[Route] = Field(default_factory=list)
    requires_opened: list[str] = Field(default_factory=list)
    requires_visited: list[str] = Field(default_factory=list)


class Node(StrictModel):
    """Nó do grafo de situações de uma rodada em turnos."""

    id: str
    clock: str | None = None
    messages: list[NodeMessage] = Field(default_factory=list)
    revisit_messages: list[NodeMessage] = Field(default_factory=list)
    reveal: list[str] = Field(default_factory=list)
    timer_nudge: str | None = None
    actions: list[Action] = Field(default_factory=list)
    ending: Ending | None = None
    outcome: Outcome | None = None


class GoldenAnswer(StrictModel):
    """Resposta de referência usada nos testes do corretor."""

    label: GoldenLabel
    answers: dict[str, str]
    expected_hits: list[str] = Field(default_factory=list)
    expected_misses: list[str] = Field(default_factory=list)
    opened_artifacts: list[str] = Field(default_factory=list)


class GoldenTurn(StrictModel):
    """Um turno de um caminho dourado: artefatos abertos antes e ação executada."""

    action: str
    text: str | None = None
    open: list[str] = Field(default_factory=list)


class GoldenPath(StrictModel):
    """Caminho de referência em rodada em grafo, testado de ponta a ponta pela API."""

    label: GoldenLabel
    turns: list[GoldenTurn]
    expected_ending: Ending
    expected_hits: list[str] = Field(default_factory=list)
    expected_misses: list[str] = Field(default_factory=list)


class Round(StrictModel):
    """Uma rodada: narrativa, artefatos, perguntas (linear) ou grafo, rubrica e desfecho."""

    id: str
    order: int
    title: str
    clock: str
    mode: RoundMode = RoundMode.LINEAR
    narrative: str
    artifacts: list[Artifact] = Field(default_factory=list)
    questions: list[Question] = Field(default_factory=list)
    rubric: list[Criterion]
    outcome: Outcome | None = None
    golden_answers: list[GoldenAnswer] = Field(default_factory=list)
    start: str | None = None
    nodes: list[Node] = Field(default_factory=list)
    golden_paths: list[GoldenPath] = Field(default_factory=list)

    @property
    def max_points(self) -> float:
        """Máximo da rodada: soma dos pontos positivos da rubrica."""
        return sum(c.points for c in self.rubric if c.points > 0)


class Scenario(StrictModel):
    """Cenário completo, já validado: metadados e rodadas na ordem do jogo."""

    meta: ScenarioMeta
    rounds: list[Round]

    @property
    def id(self) -> str:
        """Atalho para o id dos metadados."""
        return self.meta.id
