"""Ferramenta de linha de comando para explorar gravações e reaplicá-las no roteiro atual.

Reutiliza `ScenarioLoader`, `Database`, `SessionRecorder` e `GameService`, sem duplicar o motor.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlmodel import col, select

from oncall_quest.backend.db.database import Database
from oncall_quest.backend.db.tables import GameSession, StoredRoundResult, TurnLog
from oncall_quest.backend.domain.scenario import ActionKind, Scenario
from oncall_quest.backend.schemas import DecidedBy, RoundResult
from oncall_quest.backend.services.game import (
    PROBE_ACTION_ID,
    PROBE_PREFIX,
    ActionNotAvailableError,
    ArtifactNotFoundError,
    GameService,
    RoundAlreadyAnsweredError,
    ScenarioNotFoundError,
    SessionNotFoundError,
)
from oncall_quest.backend.services.recorder import SessionRecorder
from oncall_quest.backend.services.scenario_loader import ScenarioLoader
from oncall_quest.backend.services.scorer import RubricScorer
from oncall_quest.backend.settings import Settings

DEFAULT_EXPORT_DIR = Path("oncall_quest/playtest/recordings")
MAX_SAMPLE_DEFAULTS = 5
VAGUE_NODE_NAMES = frozenset({"n-rafael-confuso"})


@dataclass
class ReplayRoundOutcome:
    """Comparação entre a execução original e o replay no roteiro atual."""

    round_id: str
    score_before: float | None
    score_after: float | None
    max_after: float | None
    changed_criteria: list[str]
    first_divergence: str | None
    notes: list[str]


class PlaytestExplorer:
    """Executa `report`, `export` e `replay` sobre gravações de partidas."""

    def __init__(
        self,
        database: Database,
        scenarios: dict[str, dict[str, Scenario]],
    ) -> None:
        """Recebe o banco e os cenários já carregados."""
        self._database = database
        self._scenarios = scenarios
        self._recorder = SessionRecorder(scenarios, database)

    def build_report(self) -> str:
        """Gera relatório Markdown por rodada, perguntas, rota padrão, critérios e médias."""
        with self._database.session() as db:
            sessions = list(
                db.exec(select(GameSession).order_by(col(GameSession.created_at))).all()
            )
            if not sessions:
                return "# Relatório de playtest\n\nNenhuma partida encontrada.\n"

            question_stats: dict[tuple[str, str, str], list[tuple[int, str, str, str]]] = (
                defaultdict(list)
            )
            criterion_hits: dict[tuple[str, str], set[str]] = defaultdict(set)
            criterion_totals: dict[tuple[str, str], int] = defaultdict(int)
            scores_by_round: dict[str, list[float]] = defaultdict(list)

            for gs in sessions:
                try:
                    recording, debug_by_round = self._recorder._load_recording(
                        db, gs.id, include_debug=True
                    )
                except ScenarioNotFoundError, SessionNotFoundError:
                    continue
                for r_view in recording.rounds:
                    debug_steps = debug_by_round.get(r_view.round_id, [])
                    for step, dbg in zip(r_view.steps, debug_steps, strict=True):
                        node_from = dbg.get("node_from") or "?"
                        node_to = dbg.get("node_to") or "?"
                        decided_by = dbg.get("decided_by") or "?"
                        key = (r_view.round_id, node_from, step.prompt or "(sem prompt)")
                        question_stats[key].append((step.seconds, decided_by, node_to, step.answer))
                    if r_view.result is not None:
                        scores_by_round[r_view.round_id].append(r_view.result.score)
                        for crit in r_view.result.criteria:
                            ckey = (r_view.round_id, crit.id)
                            criterion_totals[ckey] += 1
                            if crit.hit:
                                criterion_hits[ckey].add(gs.id)

        round_ids = sorted(
            {rid for rid, _, _ in question_stats}
            | set(scores_by_round)
            | {rid for rid, _ in criterion_totals}
        )
        lines: list[str] = [
            "# Relatório de playtest",
            "",
            f"Partidas analisadas: **{len(sessions)}**",
        ]
        for round_id in round_ids:
            lines.extend(["", f"## Rodada `{round_id}`", ""])
            r_scores = scores_by_round.get(round_id, [])
            if r_scores:
                avg = statistics.mean(r_scores)
                lines.append(
                    f"- Nota média: **{avg:.2f}** ({len(r_scores)} rodada(s) concluída(s))"
                )
            else:
                lines.append("- Nota média: sem rodadas concluídas")

            lines.extend(
                [
                    "",
                    "### Perguntas",
                    "",
                    "| Nó | Prompt | Vezes | % default | % não reconhecida ou vaga | Mediana (s) |",
                    "|---|---|---:|---:|---:|---:|",
                ]
            )
            default_samples: list[tuple[str, str, list[str]]] = []
            for (rid, node_from, prompt), entries in sorted(question_stats.items()):
                if rid != round_id:
                    continue
                total = len(entries)
                defaults = [ans for _, dec, _, ans in entries if dec == DecidedBy.DEFAULT]
                vagues = [
                    ans for _, dec, nto, ans in entries if self._is_vague_or_default(dec, nto)
                ]
                pct_default = (len(defaults) / total) * 100 if total else 0.0
                pct_vague = (len(vagues) / total) * 100 if total else 0.0
                median_s = statistics.median(sec for sec, _, _, _ in entries)
                safe_prompt = prompt.replace("|", "\\|").replace("\n", " ")
                lines.append(
                    f"| `{node_from}` | {safe_prompt} | {total} | {pct_default:.0f}% | "
                    f"{pct_vague:.0f}% | {median_s:.0f} |"
                )
                if vagues:
                    default_samples.append((node_from, safe_prompt, vagues[:MAX_SAMPLE_DEFAULTS]))

            if default_samples:
                lines.extend(["", "### Amostras que caíram na rota padrão ou vaga", ""])
                for node_from, safe_prompt, samples in default_samples:
                    lines.append(f"- `{node_from}` — {safe_prompt}")
                    for sample in samples:
                        clean = sample.replace("\n", " ")
                        lines.append(f"  - `{clean}`")

            r_criteria = sorted(cid for rid, cid in criterion_totals if rid == round_id)
            if r_criteria:
                lines.extend(
                    [
                        "",
                        "### Critérios",
                        "",
                        "| Critério | Partidas que acertaram | Total |",
                        "|---|---:|---:|",
                    ]
                )
                for cid in r_criteria:
                    hits = len(criterion_hits.get((round_id, cid), set()))
                    tot = criterion_totals[(round_id, cid)]
                    lines.append(f"| `{cid}` | {hits} | {tot} |")

        return "\n".join(lines) + "\n"

    def export_all(self, out_dir: Path) -> int:
        """Grava um JSON por partida na pasta indicada e devolve quantos arquivos criou."""
        out_dir.mkdir(parents=True, exist_ok=True)
        count = 0
        with self._database.session() as db:
            sessions = list(
                db.exec(select(GameSession).order_by(col(GameSession.created_at))).all()
            )
            for gs in sessions:
                try:
                    payload = self._recorder.export_session(db, gs.id)
                except ScenarioNotFoundError, SessionNotFoundError:
                    continue
                target = out_dir / f"{gs.id}.json"
                target.write_text(
                    json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8",
                )
                count += 1
        return count

    def replay_all(self) -> str:
        """Reaplica todas as partidas do banco e resume em tabela no final."""
        with self._database.session() as db:
            session_ids = [
                gs.id
                for gs in db.exec(select(GameSession).order_by(col(GameSession.created_at))).all()
            ]
        if not session_ids:
            return "# Replay geral\n\nNenhuma partida encontrada.\n"

        sections: list[str] = []
        summary_rows: list[str] = [
            "## Resumo geral",
            "",
            "| Partida | Rodada | Nota antes | Nota depois |",
            "|---|---|---:|---:|",
        ]
        for session_id in session_ids:
            try:
                section, outcomes = self._replay_session_outcomes(session_id)
            except ScenarioNotFoundError, SessionNotFoundError:
                continue
            sections.append(section)
            for out in outcomes:
                before = f"{out.score_before:.1f}" if out.score_before is not None else "n/d"
                if out.score_after is not None and out.max_after is not None:
                    after = f"{out.score_after:.1f}/{out.max_after:.1f}"
                else:
                    after = "incompleta"
                summary_rows.append(f"| `{session_id}` | `{out.round_id}` | {before} | {after} |")
        return "\n".join([*sections, *summary_rows, ""])

    def replay_session(self, session_id: str) -> str:
        """Reaplica uma partida do banco no roteiro atual em SQLite em memória."""
        text, _ = self._replay_session_outcomes(session_id)
        return text

    def _replay_session_outcomes(self, session_id: str) -> tuple[str, list[ReplayRoundOutcome]]:
        """Executa o replay de uma partida do banco e devolve texto e resultados."""
        with self._database.session() as db:
            payload = self._recorder.export_session(db, session_id)
            logs = list(
                db.exec(
                    select(TurnLog)
                    .where(col(TurnLog.session_id) == session_id)
                    .order_by(col(TurnLog.round_id), col(TurnLog.seq))
                ).all()
            )
            results = {
                row.round_id: RoundResult.model_validate_json(row.result_json)
                for row in db.exec(
                    select(StoredRoundResult).where(col(StoredRoundResult.session_id) == session_id)
                ).all()
            }
        action_ids_by_round: dict[str, list[str]] = defaultdict(list)
        for log in logs:
            action_ids_by_round[log.round_id].append(log.action_id)
        outcomes = self._run_replay(payload, action_ids_by_round, results)
        return self._format_replay(payload["session_id"], outcomes), outcomes

    def replay_json(self, json_path: Path) -> str:
        """Reaplica um JSON exportado pelo comando `export` no roteiro atual."""
        payload = json.loads(json_path.read_text(encoding="utf-8"))
        results: dict[str, RoundResult] = {}
        for r_data in payload.get("rounds", []):
            if r_data.get("result") is not None:
                results[r_data["round_id"]] = RoundResult.model_validate(r_data["result"])
        outcomes = self._run_replay(payload, {}, results)
        return self._format_replay(payload.get("session_id", json_path.stem), outcomes)

    def _run_replay(
        self,
        payload: dict[str, Any],
        action_ids_by_round: dict[str, list[str]],
        original_results: dict[str, RoundResult],
    ) -> list[ReplayRoundOutcome]:
        """Executa o replay passo a passo usando `GameService` em SQLite em memória."""
        memory_db = Database("sqlite://")
        memory_db.create_tables()
        replay_game = GameService(self._scenarios, memory_db, RubricScorer())
        outcomes: list[ReplayRoundOutcome] = []

        for r_data in payload.get("rounds", []):
            round_id: str = r_data["round_id"]
            created = replay_game.create_session(
                payload["scenario_id"],
                stack=payload.get("stack"),
                round_id=round_id,
            )
            sid = created.session_id
            steps: list[dict[str, Any]] = r_data.get("steps", [])
            recorded_actions = action_ids_by_round.get(round_id, [])
            notes: list[str] = []
            first_divergence: str | None = None
            new_result: RoundResult | None = None

            for idx, step in enumerate(steps):
                for art in step.get("opened", []):
                    try:
                        replay_game.open_artifact(sid, art["id"])
                    except ArtifactNotFoundError:
                        notes.append(f"Passo {idx}: tela `{art['id']}` não existe mais.")

                turn_state = replay_game.get_turn(sid, round_id)
                if turn_state.result is not None:
                    notes.append(
                        f"Sobram {len(steps) - idx} resposta(s): a rodada já terminou antes."
                    )
                    new_result = turn_state.result
                    break

                original_action_id = recorded_actions[idx] if idx < len(recorded_actions) else None
                chosen_action_id = self._pick_replay_action(turn_state, original_action_id, step)
                if chosen_action_id is None:
                    notes.append(
                        f"Passo {idx}: não encontrei ação compatível no roteiro atual "
                        "(nem resposta única em texto)."
                    )
                    break

                answer_text = step.get("answer")
                try:
                    after = replay_game.take_turn(sid, round_id, chosen_action_id, answer_text)
                except (ActionNotAvailableError, RoundAlreadyAnsweredError) as exc:
                    notes.append(f"Passo {idx}: falha ao reaplicar turno ({exc}).")
                    break

                if first_divergence is None and "debug" in step:
                    expected_node_to = step["debug"].get("node_to")
                    if expected_node_to and after.node_id != expected_node_to:
                        clean_answer = str(answer_text or "").replace("\n", " ")
                        first_divergence = (
                            f'passo {idx} ("{clean_answer}"): '
                            f"antes `{expected_node_to}`, agora `{after.node_id}`"
                        )
                if after.result is not None:
                    new_result = after.result

            if new_result is None:
                final_state = replay_game.get_turn(sid, round_id)
                if final_state.result is not None:
                    new_result = final_state.result
                else:
                    notes.append(
                        "Faltam respostas: as respostas gravadas acabaram antes do fim da rodada."
                    )

            orig = original_results.get(round_id)
            changed = self._diff_criteria(orig, new_result)
            outcomes.append(
                ReplayRoundOutcome(
                    round_id=round_id,
                    score_before=orig.score if orig is not None else None,
                    score_after=new_result.score if new_result is not None else None,
                    max_after=new_result.max if new_result is not None else None,
                    changed_criteria=changed,
                    first_divergence=first_divergence,
                    notes=notes,
                )
            )
        return outcomes

    @staticmethod
    def _pick_replay_action(
        turn_state: Any,
        original_action_id: str | None,
        step: dict[str, Any],
    ) -> str | None:
        """Escolhe a ação no nó atual: mesma id, probe ou única resposta em texto."""
        if turn_state.probe is not None:
            return PROBE_ACTION_ID
        avail_ids = {a.id for a in turn_state.actions}
        if original_action_id is not None:
            clean_id = (
                PROBE_ACTION_ID
                if original_action_id.startswith(PROBE_PREFIX)
                else original_action_id
            )
            if clean_id in avail_ids:
                return clean_id
        for action in turn_state.actions:
            if action.prompt and action.prompt == step.get("prompt"):
                return action.id
            if action.label == step.get("prompt"):
                return action.id
            if action.kind == ActionKind.CHOICE and action.label == step.get("answer"):
                return action.id
        replies = [a.id for a in turn_state.actions if a.kind == ActionKind.REPLY]
        if len(replies) == 1:
            return replies[0]
        return None

    @staticmethod
    def _diff_criteria(before: RoundResult | None, after: RoundResult | None) -> list[str]:
        """Lista critérios cujo acerto/parcial mudou entre o original e o replay."""
        if before is None or after is None:
            return []
        before_map = {c.id: (c.hit, c.partial) for c in before.criteria}
        after_map = {c.id: (c.hit, c.partial) for c in after.criteria}
        changed: list[str] = []
        for cid in sorted(set(before_map) | set(after_map)):
            if before_map.get(cid) != after_map.get(cid):
                changed.append(f"`{cid}`: {before_map.get(cid)} -> {after_map.get(cid)}")
        return changed

    @staticmethod
    def _is_vague_or_default(decided_by: str, node_to: str) -> bool:
        """Indica se o turno caiu na rota padrão ou num nó de resposta rasa/vaga/confusa."""
        return (
            decided_by == DecidedBy.DEFAULT
            or node_to.endswith("-raso")
            or node_to.endswith("-vago")
            or node_to in VAGUE_NODE_NAMES
        )

    @staticmethod
    def _format_replay(label: str, outcomes: list[ReplayRoundOutcome]) -> str:
        """Formata o resultado do replay em Markdown."""
        lines = [f"# Replay `{label}`", ""]
        for out in outcomes:
            before = f"{out.score_before:.1f}" if out.score_before is not None else "n/d"
            if out.score_after is not None and out.max_after is not None:
                after = f"{out.score_after:.1f}/{out.max_after:.1f}"
            else:
                after = "incompleta"
            lines.append(f"## Rodada `{out.round_id}`")
            lines.append(f"- Nota: **{before}** -> **{after}**")
            if out.first_divergence:
                lines.append(f"- Primeira divergência: {out.first_divergence}")
            else:
                lines.append("- Caminho: sem divergência detectada")
            if out.changed_criteria:
                lines.append("- Critérios alterados: " + ", ".join(out.changed_criteria))
            else:
                lines.append("- Critérios alterados: nenhum")
            for note in out.notes:
                lines.append(f"- Aviso: {note}")
            lines.append("")
        return "\n".join(lines)


class ExploreCli:
    """Interface de linha de comando para `report`, `export` e `replay`."""

    @staticmethod
    def run(argv: list[str]) -> str:
        """Interpreta os argumentos e devolve a saída textual do comando."""
        settings = Settings.from_env()
        parser = argparse.ArgumentParser(
            description="Explora gravações de partidas do OnCall Quest."
        )
        parser.add_argument(
            "--db",
            default=settings.database_url,
            help="URL do banco (padrão: DATABASE_URL das configurações).",
        )
        commands = parser.add_subparsers(dest="command", required=True)
        commands.add_parser("report", help="gera relatório Markdown das gravações")
        export_cmd = commands.add_parser("export", help="exporta um JSON por partida")
        export_cmd.add_argument(
            "--out",
            type=Path,
            default=DEFAULT_EXPORT_DIR,
            help="pasta de saída dos JSONs.",
        )
        replay_cmd = commands.add_parser(
            "replay", help="reaplica uma ou todas as partidas no roteiro atual em memória"
        )
        replay_target = replay_cmd.add_mutually_exclusive_group(required=False)
        replay_target.add_argument("--session", help="id da partida no banco")
        replay_target.add_argument("--json", type=Path, help="arquivo JSON exportado")

        args = parser.parse_args(argv)
        scenarios = ScenarioLoader(settings.scenarios_dir).load_all()
        database = Database(args.db, settings.db_schema)
        database.create_tables()
        explorer = PlaytestExplorer(database, scenarios)

        match args.command:
            case "report":
                return explorer.build_report()
            case "export":
                count = explorer.export_all(args.out)
                return f"Exportadas {count} partida(s) em {args.out}\n"
            case "replay":
                if args.session:
                    return explorer.replay_session(args.session)
                if args.json:
                    return explorer.replay_json(args.json)
                return explorer.replay_all()
            case _:
                return ""


if __name__ == "__main__":
    sys.stdout.write(ExploreCli.run(sys.argv[1:]))
