"""Carregamento e validação estrita dos cenários de PR na inicialização da aplicação."""

from pathlib import Path

import yaml
from pydantic import BaseModel, Field, ValidationError

from oncall_review.backend.domain.categories import CategoryCatalog, CategoryId
from oncall_review.backend.domain.scenario import (
    AnswerKey,
    Difficulty,
    ExampleComment,
    ExampleReview,
    Grade,
    IssueKey,
    LineRef,
    LineSide,
    MinorNote,
    PrMetadata,
    Scenario,
    ScenarioFile,
    Severity,
    SuspiciousCorrectLine,
    Verdict,
)
from oncall_review.backend.schemas import ReviewCommentInput
from oncall_review.backend.services.diff import DiffBuilder
from oncall_review.backend.services.scorer import ReviewScorer


class ScenarioLoadError(Exception):
    """Erro de conteúdo em um cenário; impede a subida da aplicação."""


class _PrYaml(BaseModel):
    """Metadados do PR em `scenario.yaml`."""

    number: int = Field(ge=1)
    author: str = Field(min_length=1)
    source_branch: str = Field(min_length=1)
    target_branch: str = Field(min_length=1)
    commits: int = Field(ge=1)


class _ScenarioYaml(BaseModel):
    """Esquema de `scenario.yaml` (visível ao jogador)."""

    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    difficulty: Difficulty
    estimated_minutes: int = Field(ge=1)
    pr: _PrYaml
    description: str = Field(min_length=1)
    context: str = Field(min_length=1)
    files: list[str] = Field(min_length=1)


class _LineSelectorYaml(BaseModel):
    """Seletor de linha por texto exato no diff (independente da numeração)."""

    file: str = Field(min_length=1)
    side: LineSide
    text: str
    occurrence: int = Field(default=1, ge=1)


class _IssueYaml(BaseModel):
    """Problema no `gabarito.yaml`."""

    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    severity: Severity
    weight: int = Field(gt=0)
    accepted_categories: list[CategoryId] = Field(min_length=1)
    accepted_lines: list[_LineSelectorYaml] = Field(min_length=1)
    explanation: str = Field(min_length=1)
    production_impact: str = Field(min_length=1)
    fix: str = Field(min_length=1)


class _SuspiciousCorrectYaml(BaseModel):
    """Linha correta que costuma chamar atenção do revisor."""

    id: str = Field(min_length=1)
    line: _LineSelectorYaml
    reason: str = Field(min_length=1)


class _MinorNoteYaml(BaseModel):
    """Observação válida mas menor, sem ponto nem desconto."""

    id: str = Field(min_length=1)
    lines: list[_LineSelectorYaml] = Field(min_length=1)
    reason: str = Field(min_length=1)


class _ExampleCommentYaml(BaseModel):
    """Marcação em uma revisão de exemplo do gabarito."""

    line: _LineSelectorYaml
    category: CategoryId
    note: str = ""


class _ExampleReviewYaml(BaseModel):
    """Revisão de referência que precisa bater a nota declarada na subida."""

    name: str = Field(min_length=1)
    verdict: Verdict
    comments: list[_ExampleCommentYaml] = Field(default_factory=list)
    expected_score: int = Field(ge=0, le=100)
    expected_grade: Grade


class _GabaritoYaml(BaseModel):
    """Esquema completo de `gabarito.yaml`."""

    issues: list[_IssueYaml] = Field(min_length=1)
    suspicious_correct: list[_SuspiciousCorrectYaml] = Field(default_factory=list)
    minor_notes: list[_MinorNoteYaml] = Field(default_factory=list)
    example_reviews: list[_ExampleReviewYaml] = Field(min_length=1)


class ScenarioLoader:
    """Lê todos os cenários do diretório configurado e valida conteúdo e gabarito."""

    def __init__(self, scenarios_dir: Path, scorer: ReviewScorer | None = None) -> None:
        """Recebe a pasta raiz dos cenários e o corretor usado para validar exemplos."""
        self.scenarios_dir = scenarios_dir
        self.scorer = scorer or ReviewScorer()

    def load_all(self) -> list[Scenario]:
        """Carrega todos os cenários ordenados por dificuldade e identificador."""
        if not self.scenarios_dir.exists():
            raise ScenarioLoadError(f"Diretório de cenários não encontrado: {self.scenarios_dir}")

        scenarios: list[Scenario] = []
        seen_ids: set[str] = set()
        for entry in sorted(self.scenarios_dir.iterdir()):
            if not entry.is_dir() or entry.name.startswith("."):
                continue
            scenario = self.load_one(entry)
            if scenario.id in seen_ids:
                raise ScenarioLoadError(f"Cenário duplicado: {scenario.id}")
            seen_ids.add(scenario.id)
            scenarios.append(scenario)

        order = {Difficulty.EASY: 0, Difficulty.MEDIUM: 1, Difficulty.HARD: 2}
        scenarios.sort(key=lambda item: (order[item.difficulty], item.id))
        return scenarios

    def load_one(self, folder: Path) -> Scenario:
        """Carrega e valida um único cenário a partir da sua pasta."""
        scenario_data = self._read_yaml(folder / "scenario.yaml", _ScenarioYaml)
        gabarito_data = self._read_yaml(folder / "gabarito.yaml", _GabaritoYaml)

        if scenario_data.id != folder.name:
            raise ScenarioLoadError(
                f"Cenário '{scenario_data.id}' não coincide com o nome da pasta '{folder.name}'."
            )

        files = self._load_files(folder, scenario_data.files)
        files_by_path = {file.path: file for file in files}

        answer_key = self._build_answer_key(scenario_data.id, files_by_path, gabarito_data)
        scenario = Scenario(
            id=scenario_data.id,
            title=scenario_data.title,
            summary=scenario_data.summary,
            difficulty=scenario_data.difficulty,
            estimated_minutes=scenario_data.estimated_minutes,
            pr=PrMetadata(
                number=scenario_data.pr.number,
                author=scenario_data.pr.author,
                source_branch=scenario_data.pr.source_branch,
                target_branch=scenario_data.pr.target_branch,
                commits=scenario_data.pr.commits,
            ),
            description=scenario_data.description.strip(),
            context=scenario_data.context.strip(),
            files=tuple(files),
            answer_key=answer_key,
        )
        self._verify_example_reviews(scenario)
        return scenario

    def _read_yaml[T: BaseModel](self, path: Path, model: type[T]) -> T:
        """Lê e valida um arquivo YAML com Pydantic."""
        if not path.exists():
            raise ScenarioLoadError(f"Arquivo obrigatório ausente: {path}")
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise ScenarioLoadError(f"YAML inválido em {path}: {exc}") from exc
        if not isinstance(raw, dict):
            raise ScenarioLoadError(f"Conteúdo de {path} precisa ser um mapeamento YAML.")
        try:
            return model.model_validate(raw)
        except ValidationError as exc:
            raise ScenarioLoadError(f"Esquema inválido em {path}: {exc}") from exc

    def _load_files(self, folder: Path, declared_files: list[str]) -> list[ScenarioFile]:
        """Monta o diff de todos os arquivos listados em `scenario.yaml`."""
        base_dir = folder / "base"
        head_dir = folder / "head"
        if not base_dir.is_dir() or not head_dir.is_dir():
            raise ScenarioLoadError(f"Pastas base/ e head/ obrigatórias em {folder}")

        actual_rel_paths = {
            str(p.relative_to(root).as_posix())
            for root in (base_dir, head_dir)
            for p in root.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts
        }
        declared_set = set(declared_files)
        if len(declared_set) != len(declared_files):
            raise ScenarioLoadError(f"Lista de arquivos duplicada em {folder / 'scenario.yaml'}")

        missing = declared_set - actual_rel_paths
        if missing:
            raise ScenarioLoadError(
                f"Arquivos declarados ausentes em base/ e head/ ({folder.name}): {sorted(missing)}"
            )
        undeclared = actual_rel_paths - declared_set
        if undeclared:
            raise ScenarioLoadError(
                f"Arquivos em base/ ou head/ não declarados em scenario.yaml ({folder.name}): "
                f"{sorted(undeclared)}"
            )

        files: list[ScenarioFile] = []
        for rel_path in declared_files:
            base_path = base_dir / rel_path
            head_path = head_dir / rel_path
            base_content = base_path.read_text(encoding="utf-8") if base_path.exists() else None
            head_content = head_path.read_text(encoding="utf-8") if head_path.exists() else None
            files.append(DiffBuilder.build_file(rel_path, base_content, head_content))
        return files

    def _resolve_selector(
        self,
        scenario_id: str,
        files_by_path: dict[str, ScenarioFile],
        selector: _LineSelectorYaml,
        label: str,
    ) -> LineRef:
        """Resolve `(file, side, text, occurrence)` para uma linha visível no diff."""
        file = files_by_path.get(selector.file)
        if file is None:
            raise ScenarioLoadError(
                f"[{scenario_id}] {label}: arquivo '{selector.file}' não existe no PR."
            )

        matches: list[LineRef] = []
        target = selector.text.strip()
        for hunk in file.hunks:
            for diff_line in hunk.lines:
                ref = diff_line.comment_ref(file.path)
                if ref.side != selector.side:
                    continue
                if diff_line.content.strip() == target:
                    matches.append(ref)

        if len(matches) < selector.occurrence:
            raise ScenarioLoadError(
                f"[{scenario_id}] {label}: trecho '{target}' (lado {selector.side}, "
                f"ocorrência {selector.occurrence}) não encontrado no diff de '{selector.file}'."
            )
        return matches[selector.occurrence - 1]

    def _build_answer_key(
        self,
        scenario_id: str,
        files_by_path: dict[str, ScenarioFile],
        data: _GabaritoYaml,
    ) -> AnswerKey:
        """Constrói e valida pesos, categorias, sobreposições e exemplos do gabarito."""
        rules = CategoryCatalog.rules()
        total_weight = sum(issue.weight for issue in data.issues)
        if total_weight != rules.total_issue_points:
            raise ScenarioLoadError(
                f"[{scenario_id}] Pesos dos problemas somam {total_weight}, "
                f"esperado {rules.total_issue_points}."
            )

        seen_issue_ids: set[str] = set()
        claimed_by_issue: dict[tuple[str, LineSide, int], str] = {}
        issues: list[IssueKey] = []

        for raw_issue in data.issues:
            if raw_issue.id in seen_issue_ids:
                raise ScenarioLoadError(f"[{scenario_id}] Problema duplicado: '{raw_issue.id}'.")
            seen_issue_ids.add(raw_issue.id)

            if raw_issue.weight % 2 != 0:
                raise ScenarioLoadError(
                    f"[{scenario_id}] Peso de '{raw_issue.id}' "
                    f"({raw_issue.weight}) precisa ser par."
                )

            resolved_refs: list[LineRef] = []
            seen_in_issue: set[tuple[str, LineSide, int]] = set()
            for selector in raw_issue.accepted_lines:
                ref = self._resolve_selector(
                    scenario_id, files_by_path, selector, f"problema '{raw_issue.id}'"
                )
                key = ref.key()
                if key in seen_in_issue:
                    raise ScenarioLoadError(
                        f"[{scenario_id}] Problema '{raw_issue.id}' repete a linha {key}."
                    )
                if key in claimed_by_issue:
                    raise ScenarioLoadError(
                        f"[{scenario_id}] Linha {key} disputada por "
                        f"'{claimed_by_issue[key]}' e '{raw_issue.id}'."
                    )
                seen_in_issue.add(key)
                claimed_by_issue[key] = raw_issue.id
                resolved_refs.append(ref)

            issues.append(
                IssueKey(
                    id=raw_issue.id,
                    title=raw_issue.title,
                    severity=raw_issue.severity,
                    weight=raw_issue.weight,
                    accepted_categories=tuple(raw_issue.accepted_categories),
                    accepted_lines=tuple(resolved_refs),
                    primary_line=resolved_refs[0],
                    explanation=raw_issue.explanation.strip(),
                    production_impact=raw_issue.production_impact.strip(),
                    fix=raw_issue.fix.strip(),
                )
            )

        suspicious: list[SuspiciousCorrectLine] = []
        claimed_suspicious: set[tuple[str, LineSide, int]] = set()
        for raw_susp in data.suspicious_correct:
            ref = self._resolve_selector(
                scenario_id, files_by_path, raw_susp.line, f"suspeita '{raw_susp.id}'"
            )
            key = ref.key()
            if key in claimed_by_issue:
                raise ScenarioLoadError(
                    f"[{scenario_id}] Linha correta suspeita '{raw_susp.id}' sobrepõe "
                    f"problema '{claimed_by_issue[key]}'."
                )
            if key in claimed_suspicious:
                raise ScenarioLoadError(f"[{scenario_id}] Linha correta suspeita duplicada: {key}.")
            claimed_suspicious.add(key)
            suspicious.append(
                SuspiciousCorrectLine(id=raw_susp.id, line=ref, reason=raw_susp.reason.strip())
            )

        minor_notes: list[MinorNote] = []
        claimed_minor: set[tuple[str, LineSide, int]] = set()
        for raw_minor in data.minor_notes:
            refs: list[LineRef] = []
            for selector in raw_minor.lines:
                ref = self._resolve_selector(
                    scenario_id, files_by_path, selector, f"observação menor '{raw_minor.id}'"
                )
                key = ref.key()
                if key in claimed_by_issue:
                    raise ScenarioLoadError(
                        f"[{scenario_id}] Observação menor '{raw_minor.id}' sobrepõe "
                        f"problema '{claimed_by_issue[key]}'."
                    )
                if key in claimed_suspicious:
                    raise ScenarioLoadError(
                        f"[{scenario_id}] Observação menor '{raw_minor.id}' sobrepõe "
                        "linha suspeita."
                    )
                if key in claimed_minor:
                    raise ScenarioLoadError(
                        f"[{scenario_id}] Observação menor duplicada na linha {key}."
                    )
                claimed_minor.add(key)
                refs.append(ref)
            minor_notes.append(
                MinorNote(id=raw_minor.id, lines=tuple(refs), reason=raw_minor.reason.strip())
            )

        example_reviews: list[ExampleReview] = []
        for raw_example in data.example_reviews:
            comments: list[ExampleComment] = []
            for raw_comment in raw_example.comments:
                ref = self._resolve_selector(
                    scenario_id,
                    files_by_path,
                    raw_comment.line,
                    f"exemplo '{raw_example.name}'",
                )
                comments.append(
                    ExampleComment(
                        file=ref.file,
                        side=ref.side,
                        line=ref.line,
                        category=raw_comment.category,
                        note=raw_comment.note,
                    )
                )
            example_reviews.append(
                ExampleReview(
                    name=raw_example.name,
                    verdict=raw_example.verdict,
                    comments=tuple(comments),
                    expected_score=raw_example.expected_score,
                    expected_grade=raw_example.expected_grade,
                )
            )

        return AnswerKey(
            issues=tuple(issues),
            suspicious_correct=tuple(suspicious),
            minor_notes=tuple(minor_notes),
            example_reviews=tuple(example_reviews),
        )

    def _verify_example_reviews(self, scenario: Scenario) -> None:
        """Executa cada revisão de exemplo e exige nota e conceito idênticos aos declarados."""
        for example in scenario.answer_key.example_reviews:
            inputs = [
                ReviewCommentInput(
                    file=comment.file,
                    side=comment.side,
                    line=comment.line,
                    category=comment.category,
                    note=comment.note,
                )
                for comment in example.comments
            ]
            result = self.scorer.score(scenario, example.verdict, inputs)
            if result.score != example.expected_score or result.grade != example.expected_grade:
                raise ScenarioLoadError(
                    f"[{scenario.id}] Exemplo '{example.name}' deu "
                    f"{result.score} ({result.grade}), esperado "
                    f"{example.expected_score} ({example.expected_grade})."
                )
