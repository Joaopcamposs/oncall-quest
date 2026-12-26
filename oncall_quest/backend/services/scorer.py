"""Corretor determinístico por rubrica: sem rede e sem LLM."""

import logging
import re
import unicodedata

from oncall_quest.backend.domain.scenario import (
    Criterion,
    CriterionKind,
    Ending,
    Node,
    Round,
    TermAlias,
)
from oncall_quest.backend.schemas import CriterionResult, Grade, HitSource, JudgeStatus, RoundResult
from oncall_quest.backend.services.judge import JudgeVerdict, VerdictResult

MAX_PROBES_PER_ROUND = 2
MIN_QUOTE_ALNUM_LENGTH = 10
logger = logging.getLogger(__name__)


class TextMatcher:
    """Normalização e casamento de padrões de texto para rubrica e rotas."""

    @staticmethod
    def normalize(text: str) -> str:
        """Tira acentos, passa para minúsculas e colapsa espaços para casar sem grafia exata."""
        decomposed = unicodedata.normalize("NFKD", text)
        stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
        return re.sub(r"\s+", " ", stripped.lower()).strip()

    @staticmethod
    def canonicalize(normalized: str, terms: list[TermAlias]) -> str:
        """Troca variantes normalizadas pelo termo canônico, por palavra inteira."""
        if not terms or not normalized:
            return normalized
        pairs: list[tuple[str, str]] = []
        for alias in terms:
            canonical = TextMatcher.normalize(alias.canonical)
            for variant in alias.variants:
                norm_variant = TextMatcher.normalize(variant)
                if norm_variant:
                    pairs.append((norm_variant, canonical))
        if not pairs:
            return normalized
        # Variantes mais longas primeiro para evitar troca parcial de prefixos.
        pairs.sort(key=lambda item: len(item[0]), reverse=True)
        mapping = dict(pairs)
        alternation = "|".join(re.escape(variant) for variant, _ in pairs)
        pattern = re.compile(rf"(?<!\w)(?:{alternation})(?!\w)")
        return pattern.sub(lambda match: mapping[match.group(0)], normalized)

    @staticmethod
    def is_regex(pattern: str) -> bool:
        """Alternativa escrita entre barras (`/.../`) é expressão regular; o resto é substring."""
        return len(pattern) >= 2 and pattern.startswith("/") and pattern.endswith("/")

    @staticmethod
    def alternative_matches(alternative: str, text: str) -> bool:
        """Confere uma alternativa contra o texto já normalizado."""
        if TextMatcher.is_regex(alternative):
            return re.search(alternative[1:-1], text) is not None
        return TextMatcher.normalize(alternative) in text

    @staticmethod
    def match_groups(groups: list[list[str]], text: str) -> bool:
        """E entre os grupos, OU dentro de cada grupo. Sem grupos, não casa."""
        if not groups:
            return False
        return all(
            any(TextMatcher.alternative_matches(alt, text) for alt in group) for group in groups
        )

    @staticmethod
    def match_criterion(criterion: Criterion, text: str) -> bool:
        """Acerta se `match` da base ou qualquer `match` alternativo em `match_extra` casar."""
        if TextMatcher.match_groups(criterion.match, text):
            return True
        return any(TextMatcher.match_groups(alt, text) for alt in criterion.match_extra)

    @staticmethod
    def validate_match_groups(groups: list[list[str]], context: str) -> list[str]:
        """Confere grupos de `match`: não podem ser vazios e toda regex precisa compilar."""
        errors: list[str] = []
        for group in groups:
            if not group:
                errors.append(f"{context} tem grupo de match vazio")
            for alternative in group:
                if TextMatcher.is_regex(alternative):
                    try:
                        re.compile(alternative[1:-1])
                    except re.error as exc:
                        errors.append(f"{context} regex inválida {alternative!r}: {exc}")
        return errors


class RubricScorer:
    """Corrige as respostas de uma rodada pela rubrica do cenário.

    É injetado em `create_app`, que é o ponto de troca por um corretor diferente (por exemplo,
    um juiz LLM). Não há interface comum enquanto existir uma só implementação.
    """

    @staticmethod
    def grade_for(score: float, max_points: float) -> Grade:
        """Nota pelo percentual do máximo: S >= 90%, A >= 75%, B >= 55%, C no resto."""
        if max_points <= 0:
            return Grade.C
        percent = max(score, 0) / max_points
        if percent >= 0.90:
            return Grade.S
        if percent >= 0.75:
            return Grade.A
        if percent >= 0.55:
            return Grade.B
        return Grade.C

    def score(
        self, round: Round, answers: dict[str, str], opened_artifacts: set[str]
    ) -> RoundResult:
        """Pontua uma rodada linear; `next_round_id` fica vazio, quem conhece a ordem preenche."""
        normalized = {qid: TextMatcher.normalize(text) for qid, text in answers.items()}
        # O ponto separa as respostas: sem ele, um padrão limitado à oração juntaria o fim de uma
        # com o começo da seguinte.
        everything = " . ".join(normalized.values())
        hits = [self._hit(c, normalized, everything, opened_artifacts) for c in round.rubric]
        assert round.outcome is not None
        return self._build_result(
            round=round,
            hits=hits,
            explanation=round.outcome.explanation,
            next_narrative=round.outcome.next_narrative,
            ending=None,
        )

    def score_graph(
        self,
        round: Round,
        replies: list[tuple[str, str]],
        opened_artifacts: set[str],
        visited_nodes: set[str],
        end_node: Node,
        terms: list[TermAlias] | None = None,
    ) -> RoundResult:
        """Pontua uma rodada em grafo usando as falas do jogador, artefatos e nós visitados."""
        normalized_replies, everything = self._normalize_replies(replies, terms)
        hits = [
            self._hit_graph(c, normalized_replies, everything, opened_artifacts, visited_nodes)
            for c in round.rubric
        ]
        assert end_node.outcome is not None
        return self._build_result(
            round=round,
            hits=hits,
            explanation=end_node.outcome.explanation,
            next_narrative=end_node.outcome.next_narrative,
            ending=end_node.ending,
        )

    @staticmethod
    def pending_probes(
        round: Round, replies: list[tuple[str, str]], terms: list[TermAlias] | None = None
    ) -> list[Criterion]:
        """Devolve até `MAX_PROBES_PER_ROUND` critérios `concept` com `probe` não acertados."""
        normalized_replies, everything = RubricScorer._normalize_replies(replies, terms)
        pending: list[Criterion] = []
        for criterion in round.rubric:
            if criterion.kind != CriterionKind.CONCEPT or criterion.probe is None:
                continue
            text = RubricScorer._criterion_text(criterion, normalized_replies, everything)
            if not TextMatcher.match_criterion(criterion, text):
                pending.append(criterion)
                if len(pending) >= MAX_PROBES_PER_ROUND:
                    break
        return pending

    @staticmethod
    def _normalize_replies(
        replies: list[tuple[str, str]], terms: list[TermAlias] | None
    ) -> tuple[list[tuple[str, str]], str]:
        """Normaliza e canonicaliza as falas do jogador, juntando todas para busca global."""
        active_terms = terms or []
        normalized_replies = [
            (action_id, TextMatcher.canonicalize(TextMatcher.normalize(text), active_terms))
            for action_id, text in replies
        ]
        return normalized_replies, " . ".join(text for _, text in normalized_replies)

    @staticmethod
    def _criterion_text(
        criterion: Criterion, normalized_replies: list[tuple[str, str]], everything: str
    ) -> str:
        """Seleciona o texto avaliado pelo critério, incluindo respostas `probe:<id>`."""
        if criterion.action_id in (None, "*"):
            return everything
        probe_action = f"probe:{criterion.id}"
        return " . ".join(
            text for aid, text in normalized_replies if aid in (criterion.action_id, probe_action)
        )

    @staticmethod
    def _build_result(
        round: Round,
        hits: list[bool],
        explanation: str,
        next_narrative: str | None,
        ending: Ending | None,
    ) -> RoundResult:
        """Consolida os acertos da rubrica em nota, critérios e desfecho."""
        results: list[CriterionResult] = []
        total = 0.0
        for criterion, hit in zip(round.rubric, hits, strict=True):
            earned = criterion.points if hit else 0.0
            total += earned
            results.append(
                CriterionResult(
                    id=criterion.id,
                    label=criterion.label,
                    kind=criterion.kind,
                    points=criterion.points,
                    earned=earned,
                    hit=hit,
                    feedback=criterion.feedback_hit if hit else criterion.feedback_miss,
                    source=HitSource.REGEX if hit else None,
                    quote=None,
                )
            )
        score = max(total, 0.0)
        max_points = round.max_points
        return RoundResult(
            round_id=round.id,
            score=score,
            max=max_points,
            grade=RubricScorer.grade_for(score, max_points),
            ending=ending,
            criteria=results,
            explanation=explanation,
            next_narrative=next_narrative,
        )

    @staticmethod
    def _hit(
        criterion: Criterion, normalized: dict[str, str], everything: str, opened: set[str]
    ) -> bool:
        """Diz se o critério acertou numa rodada linear."""
        if criterion.kind == CriterionKind.EVIDENCE:
            return bool(criterion.requires_artifacts_opened) and all(
                artifact in opened for artifact in criterion.requires_artifacts_opened
            )
        if criterion.question_id in (None, "*"):
            text = everything
        else:
            text = normalized.get(criterion.question_id or "", "")
        return TextMatcher.match_criterion(criterion, text)

    @staticmethod
    def _hit_graph(
        criterion: Criterion,
        normalized_replies: list[tuple[str, str]],
        everything: str,
        opened: set[str],
        visited_nodes: set[str],
    ) -> bool:
        """Diz se o critério acertou numa rodada em grafo."""
        if criterion.kind == CriterionKind.EVIDENCE:
            has_condition = bool(
                criterion.requires_artifacts_opened or criterion.requires_nodes_visited
            )
            artifacts_ok = all(a in opened for a in criterion.requires_artifacts_opened)
            nodes_ok = all(n in visited_nodes for n in criterion.requires_nodes_visited)
            return has_condition and artifacts_ok and nodes_ok

        text = RubricScorer._criterion_text(criterion, normalized_replies, everything)
        if criterion.kind == CriterionKind.PENALTY and criterion.requires_nodes_visited:
            nodes_ok = all(n in visited_nodes for n in criterion.requires_nodes_visited)
            if not nodes_ok:
                return False
            if criterion.match or criterion.match_extra:
                return TextMatcher.match_criterion(criterion, text)
            return True
        return TextMatcher.match_criterion(criterion, text)

    @staticmethod
    def is_text_criterion(criterion: Criterion) -> bool:
        """Indica se o critério é avaliado sobre o texto do jogador (e não só evidência/nó)."""
        if criterion.kind == CriterionKind.CONCEPT:
            return True
        if criterion.kind == CriterionKind.PENALTY:
            return bool(criterion.match or criterion.match_extra)
        return False

    @staticmethod
    def text_criteria(round: Round) -> list[Criterion]:
        """Lista os critérios da rubrica elegíveis para avaliação pelo juiz LLM."""
        return [c for c in round.rubric if RubricScorer.is_text_criterion(c)]

    @staticmethod
    def apply_verdicts(
        result: RoundResult,
        round: Round,
        replies: list[tuple[str, str]],
        visited_nodes: set[str],
        verdicts: list[JudgeVerdict],
    ) -> RoundResult:
        """Aplica vereditos do juiz LLM sobre o resultado da regex, exigindo citação válida."""
        verdict_map = {v.id: v for v in verdicts}
        existing_map = {c.id: c for c in result.criteria}
        updated_criteria: list[CriterionResult] = []
        total = 0.0

        for criterion in round.rubric:
            prev = existing_map[criterion.id]
            verdict = verdict_map.get(criterion.id)
            if verdict is None or not RubricScorer.is_text_criterion(criterion):
                updated_criteria.append(prev)
                total += prev.earned
                continue

            effective_result = verdict.result
            if (
                effective_result == VerdictResult.PARTIAL
                and criterion.kind == CriterionKind.PENALTY
            ):
                effective_result = VerdictResult.MISS

            if effective_result == VerdictResult.MISS:
                hit = False
                partial = False
                earned = 0.0
                source: HitSource | None = None
                quote: str | None = None
                feedback = criterion.feedback_miss
            elif RubricScorer._is_valid_verdict_evidence(
                criterion, verdict, replies, visited_nodes
            ):
                source = HitSource.LLM
                quote = verdict.quote.strip() if verdict.quote is not None else None
                if effective_result == VerdictResult.PARTIAL:
                    hit = False
                    partial = True
                    earned = criterion.points / 2
                    feedback = criterion.feedback_miss
                else:
                    hit = True
                    partial = False
                    earned = criterion.points
                    feedback = criterion.feedback_hit
            else:
                updated_criteria.append(prev)
                total += prev.earned
                continue

            total += earned
            updated_criteria.append(
                CriterionResult(
                    id=criterion.id,
                    label=criterion.label,
                    kind=criterion.kind,
                    points=criterion.points,
                    earned=earned,
                    hit=hit,
                    partial=partial,
                    feedback=feedback,
                    source=source,
                    quote=quote,
                )
            )

        score = max(total, 0.0)
        return RoundResult(
            round_id=result.round_id,
            score=score,
            max=result.max,
            grade=RubricScorer.grade_for(score, result.max),
            ending=result.ending,
            judge=JudgeStatus.OK,
            criteria=updated_criteria,
            explanation=result.explanation,
            next_narrative=result.next_narrative,
            next_round_id=result.next_round_id,
        )

    @staticmethod
    def _alnum_only(text: str) -> str:
        """Mantém apenas caracteres `[a-z0-9]` após normalizar acentos e caixa."""
        return re.sub(r"[^a-z0-9]", "", TextMatcher.normalize(text))

    @staticmethod
    def _is_eligible_reply(criterion: Criterion, reply_action_id: str) -> bool:
        """Indica se a fala pertence a uma ação aceita pelo critério."""
        if criterion.action_id in (None, "*"):
            return True
        return reply_action_id in (criterion.action_id, f"probe:{criterion.id}")

    @staticmethod
    def _log_discarded_verdict(criterion_id: str, reason: str, judge_reason: str) -> None:
        """Registra no log INFO o motivo do descarte e a conferência do juiz, se houver."""
        if judge_reason.strip():
            logger.info(
                "Veredito descartado: criterion_id=%s reason=%s judge_reason=%s",
                criterion_id,
                reason,
                judge_reason.strip(),
            )
            return
        logger.info("Veredito descartado: criterion_id=%s reason=%s", criterion_id, reason)

    @staticmethod
    def _is_valid_verdict_evidence(
        criterion: Criterion,
        verdict: JudgeVerdict,
        replies: list[tuple[str, str]],
        visited_nodes: set[str],
    ) -> bool:
        """Confere citação alfanumérica >= 10 chars em fala elegível (`turn` ou fallback)."""
        if criterion.kind == CriterionKind.PENALTY and criterion.requires_nodes_visited:
            if not all(n in visited_nodes for n in criterion.requires_nodes_visited):
                RubricScorer._log_discarded_verdict(
                    criterion.id, "nos_nao_visitados", verdict.reason
                )
                return False

        if isinstance(verdict.turn, bool) or verdict.turn is None:
            RubricScorer._log_discarded_verdict(criterion.id, "turn_invalido", verdict.reason)
            return False
        if verdict.turn < 1 or verdict.turn > len(replies):
            RubricScorer._log_discarded_verdict(criterion.id, "turn_invalido", verdict.reason)
            return False

        alnum_quote = RubricScorer._alnum_only(verdict.quote or "")
        if len(alnum_quote) < MIN_QUOTE_ALNUM_LENGTH:
            RubricScorer._log_discarded_verdict(
                criterion.id, "citacao_nao_encontrada", verdict.reason
            )
            return False

        turn_index = verdict.turn - 1
        turn_action_id, turn_text = replies[turn_index]
        turn_eligible = RubricScorer._is_eligible_reply(criterion, turn_action_id)
        if turn_eligible and alnum_quote in RubricScorer._alnum_only(turn_text):
            return True

        for idx, (action_id, reply_text) in enumerate(replies):
            if idx == turn_index:
                continue
            if not RubricScorer._is_eligible_reply(criterion, action_id):
                continue
            if alnum_quote in RubricScorer._alnum_only(reply_text):
                return True

        reason = "acao_diferente" if not turn_eligible else "citacao_nao_encontrada"
        RubricScorer._log_discarded_verdict(criterion.id, reason, verdict.reason)
        return False
