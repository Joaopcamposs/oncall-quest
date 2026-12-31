"""Modelos imutáveis de cenário, diff e gabarito."""

from dataclasses import dataclass
from enum import StrEnum

from oncall_review.backend.domain.categories import CategoryId


class Difficulty(StrEnum):
    """Nível de dificuldade exibido na lista de PRs."""

    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class Severity(StrEnum):
    """Gravidade de um problema no gabarito."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Verdict(StrEnum):
    """Decisão final do revisor ao enviar a revisão."""

    APPROVE = "approve"
    REQUEST_CHANGES = "request_changes"


class Grade(StrEnum):
    """Conceito final obtido na revisão."""

    S = "S"
    A = "A"
    B = "B"
    C = "C"


class LineSide(StrEnum):
    """Lado do diff ao qual uma marcação se refere."""

    OLD = "old"
    NEW = "new"


class DiffLineKind(StrEnum):
    """Tipo visual de uma linha no diff unificado."""

    CONTEXT = "context"
    ADDED = "added"
    REMOVED = "removed"


class FileStatus(StrEnum):
    """Situação de um arquivo entre `base/` e `head/`."""

    MODIFIED = "modified"
    ADDED = "added"
    DELETED = "deleted"
    UNCHANGED = "unchanged"


@dataclass(frozen=True, slots=True)
class LineRef:
    """Endereço exato de uma linha comentável no diff."""

    file: str
    side: LineSide
    line: int

    def key(self) -> tuple[str, LineSide, int]:
        """Chave hashável para comparação e deduplicação."""
        return (self.file, self.side, self.line)


@dataclass(frozen=True, slots=True)
class DiffLine:
    """Uma linha de um hunk do diff unificado."""

    kind: DiffLineKind
    old_line: int | None
    new_line: int | None
    content: str

    def comment_ref(self, file_path: str) -> LineRef:
        """Referência usada pelo jogador e pelo gabarito para apontar esta linha."""
        if self.kind == DiffLineKind.REMOVED:
            assert self.old_line is not None
            return LineRef(file=file_path, side=LineSide.OLD, line=self.old_line)
        assert self.new_line is not None
        return LineRef(file=file_path, side=LineSide.NEW, line=self.new_line)


@dataclass(frozen=True, slots=True)
class DiffHunk:
    """Trecho contínuo de um diff unificado."""

    old_start: int
    old_count: int
    new_start: int
    new_count: int
    lines: tuple[DiffLine, ...]


@dataclass(frozen=True, slots=True)
class ScenarioFile:
    """Arquivo do PR com diff estruturado e conteúdo completo para leitura."""

    path: str
    language: str
    status: FileStatus
    additions: int
    deletions: int
    hunks: tuple[DiffHunk, ...]
    base_content: str
    head_content: str

    def commentable_refs(self) -> frozenset[tuple[str, LineSide, int]]:
        """Conjunto de linhas visíveis no diff e aceitas para marcação."""
        refs: set[tuple[str, LineSide, int]] = set()
        for hunk in self.hunks:
            for diff_line in hunk.lines:
                refs.add(diff_line.comment_ref(self.path).key())
        return frozenset(refs)


@dataclass(frozen=True, slots=True)
class PrMetadata:
    """Metadados exibidos no cabeçalho do pull request."""

    number: int
    author: str
    source_branch: str
    target_branch: str
    commits: int


@dataclass(frozen=True, slots=True)
class IssueKey:
    """Definição completa de um problema no gabarito (nunca exposta antes do envio)."""

    id: str
    title: str
    severity: Severity
    weight: int
    accepted_categories: tuple[CategoryId, ...]
    accepted_lines: tuple[LineRef, ...]
    primary_line: LineRef
    explanation: str
    production_impact: str
    fix: str


@dataclass(frozen=True, slots=True)
class SuspiciousCorrectLine:
    """Linha que parece suspeita mas está correta dado o contexto do sistema."""

    id: str
    line: LineRef
    reason: str


@dataclass(frozen=True, slots=True)
class MinorNote:
    """Observação razoável de revisão que não conta ponto nem desconto."""

    id: str
    lines: tuple[LineRef, ...]
    reason: str


@dataclass(frozen=True, slots=True)
class ExampleComment:
    """Marcação declarada em uma revisão de exemplo do gabarito."""

    file: str
    side: LineSide
    line: int
    category: CategoryId
    note: str = ""


@dataclass(frozen=True, slots=True)
class ExampleReview:
    """Revisão de referência usada na validação de subida do cenário."""

    name: str
    verdict: Verdict
    comments: tuple[ExampleComment, ...]
    expected_score: int
    expected_grade: Grade


@dataclass(frozen=True, slots=True)
class AnswerKey:
    """Gabarito completo de um cenário, mantido separado do payload público."""

    issues: tuple[IssueKey, ...]
    suspicious_correct: tuple[SuspiciousCorrectLine, ...]
    minor_notes: tuple[MinorNote, ...]
    example_reviews: tuple[ExampleReview, ...]


@dataclass(frozen=True, slots=True)
class Scenario:
    """Cenário completo carregado e validado na inicialização."""

    id: str
    title: str
    summary: str
    difficulty: Difficulty
    estimated_minutes: int
    pr: PrMetadata
    description: str
    context: str
    files: tuple[ScenarioFile, ...]
    answer_key: AnswerKey

    def total_additions(self) -> int:
        """Soma de linhas adicionadas em todos os arquivos do PR."""
        return sum(file.additions for file in self.files)

    def total_deletions(self) -> int:
        """Soma de linhas removidas em todos os arquivos do PR."""
        return sum(file.deletions for file in self.files)

    def commentable_refs(self) -> frozenset[tuple[str, LineSide, int]]:
        """Todas as linhas comentáveis do PR."""
        refs: set[tuple[str, LineSide, int]] = set()
        for file in self.files:
            refs.update(file.commentable_refs())
        return frozenset(refs)

    def content_for_side(self, file_path: str, side: LineSide, line: int) -> str:
        """Retorna o texto da linha pedida, ou vazio se não encontrado."""
        for file in self.files:
            if file.path != file_path:
                continue
            source = file.base_content if side == LineSide.OLD else file.head_content
            lines = source.splitlines()
            if 1 <= line <= len(lines):
                return lines[line - 1]
        return ""
