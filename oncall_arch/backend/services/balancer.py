"""Busca automática para conferir as garantias de balanceamento da seção 'Nota' do DESIGN."""

from dataclasses import dataclass
from itertools import product

from oncall_arch.backend.domain.scenario import GabaritoDef, ScenarioDef
from oncall_arch.backend.services.engine import SimulationEngine


@dataclass(frozen=True, slots=True)
class FoundPath:
    """Caminho completo encontrado pela busca com sua nota final e escolhas."""

    score: float
    choices_by_round: tuple[tuple[int, ...], ...]
    structural_signature: tuple[tuple[int, ...], ...]


@dataclass(frozen=True, slots=True)
class BalanceReport:
    """Resumo verificável do balanceamento de um cenário."""

    scenario_id: str
    state_space_per_round: int
    best_score: float
    do_nothing_score: float
    all_first_score: float
    buy_max_score: float
    a_family_count: int
    distinct_a_pair: tuple[FoundPath, FoundPath] | None
    useless_options: list[tuple[str, str]]
    always_mandatory_options: list[tuple[str, str]]
    trap_found: tuple[str, str, int, int, float] | None
    family_counts: dict[str, int]


class BalanceSolver:
    """Explora combinações viáveis entre rodadas com poda por família estrutural."""

    @staticmethod
    def _precompute_round_table(
        scenario: ScenarioDef,
        all_states: list[tuple[int, ...]],
    ) -> list[list[tuple[float, float, float]]]:
        """Pré-calcula `(nota_sem_saldo, custo_mensal, saldo_delta)` por rodada e estado."""
        # A nota final usa saldo acumulado quando `use_cash_balance=True`, então guardamos
        # também uma estimativa base (saldo=0) usada apenas para ordenação de feixe.
        initial = scenario.initial_choices()
        table: list[list[tuple[float, float, float]]] = []
        for rnd in scenario.rounds:
            round_rows: list[tuple[float, float, float]] = []
            for state in all_states:
                choices = {
                    dec.id: dec.options[idx].id
                    for dec, idx in zip(scenario.decisions, state, strict=True)
                }
                sim = SimulationEngine.simulate(
                    scenario=scenario,
                    round_def=rnd,
                    choices=choices,
                    current_choices=initial,
                    current_locks={},
                    cash_balance_before=0.0,
                )
                round_rows.append((sim.score, sim.monthly_cost, sim.cash_delta))
            table.append(round_rows)
        return table

    @staticmethod
    def _simulate_sequence(
        scenario: ScenarioDef,
        sequence: tuple[tuple[int, ...], ...],
        enforce_rules: bool = True,
    ) -> tuple[float, list[float], bool]:
        """Simula uma sequência completa de estados; devolve `(média, notas, válida)`."""
        cur_choices = scenario.initial_choices()
        cur_locks = scenario.initial_locks()
        cash = 0.0
        scores: list[float] = []
        valid = True
        for rnd, state in zip(scenario.rounds, sequence, strict=True):
            chosen = {
                dec.id: dec.options[idx].id
                for dec, idx in zip(scenario.decisions, state, strict=True)
            }
            if enforce_rules:
                quote = SimulationEngine.quote(
                    scenario=scenario,
                    round_def=rnd,
                    current_choices=cur_choices,
                    current_locks=cur_locks,
                    cash_balance=cash,
                    proposed_choices=chosen,
                )
                if not quote.is_valid:
                    valid = False
                    break
            sim = SimulationEngine.simulate(
                scenario=scenario,
                round_def=rnd,
                choices=chosen,
                current_choices=cur_choices,
                current_locks=cur_locks,
                cash_balance_before=cash,
            )
            scores.append(sim.score)
            cur_choices = chosen
            cur_locks = sim.new_locks
            cash = sim.cash_balance_after
        if not scores:
            return 0.0, [], False
        return round(sum(scores) / len(scores), 1), scores, valid

    @staticmethod
    def _structural_indices(scenario: ScenarioDef, gabarito: GabaritoDef) -> list[int]:
        """Índices das decisões marcadas como estruturais."""
        if gabarito.structural_decision_ids:
            wanted = set(gabarito.structural_decision_ids)
            return [i for i, d in enumerate(scenario.decisions) if d.id in wanted]
        return [i for i, d in enumerate(scenario.decisions) if d.structural]

    @staticmethod
    def _transition_cost(
        scenario: ScenarioDef,
        prev_state: tuple[int, ...],
        prev_locks: tuple[int, ...],
        new_state: tuple[int, ...],
        round_number: int,
        data_level: int,
    ) -> tuple[bool, int, tuple[int, ...]]:
        """Valida contrato e esforço de uma transição usando apenas índices inteiros."""
        effort = 0
        next_locks = list(prev_locks)
        for i, dec in enumerate(scenario.decisions):
            prev_i = prev_state[i]
            new_i = new_state[i]
            if prev_i != new_i:
                if prev_locks[i] >= round_number:
                    return False, 0, ()
                prev_opt_id = dec.options[prev_i].id
                new_opt = dec.options[new_i]
                base = new_opt.transition_effort.get(prev_opt_id, new_opt.effort_to_adopt)
                effort += base + new_opt.effort_per_data_level * data_level
                next_locks[i] = (
                    round_number + new_opt.contract_rounds - 1 if new_opt.contract_rounds > 1 else 0
                )
            elif prev_locks[i] < round_number:
                next_locks[i] = 0
        return True, effort, tuple(next_locks)

    @staticmethod
    def _state_choices(scenario: ScenarioDef, state: tuple[int, ...]) -> dict[str, str]:
        """Converte tupla de índices em mapa `decision_id -> option_id`."""
        return {
            dec.id: dec.options[idx].id for dec, idx in zip(scenario.decisions, state, strict=True)
        }

    @staticmethod
    def _score_with_cash(
        scenario: ScenarioDef,
        round_idx: int,
        state: tuple[int, ...],
        cash_before: float,
        base_score: float,
        monthly_cost: float,
    ) -> float:
        """Recalcula a nota ajustando apenas requisitos de custo que usam saldo acumulado."""
        rnd = scenario.rounds[round_idx]
        if cash_before == 0.0 or not rnd.use_cash_balance:
            return base_score
        cost_reqs = [r for r in rnd.requirements if r.use_cash_balance and r.target is not None]
        if not cost_reqs:
            return base_score
        delta_pts = 0.0
        for req in cost_reqs:
            assert req.target is not None and req.zero_at is not None
            old_r = SimulationEngine._score_ratio_lower_better(
                monthly_cost, req.target, req.zero_at
            )
            new_r = SimulationEngine._score_ratio_lower_better(
                monthly_cost, req.target + cash_before, req.zero_at + cash_before
            )
            delta_pts += round(req.weight * new_r, 1) - round(req.weight * old_r, 1)
        return round(min(100.0, max(0.0, base_score + delta_pts)), 1)

    @staticmethod
    def _beam_search(
        scenario: ScenarioDef,
        all_states: list[tuple[int, ...]],
        round_table: list[list[tuple[float, float, float]]],
        structural_idx: list[int],
        beam_per_family: int = 8,
        global_beam: int = 180,
        forced_decision_idx: int | None = None,
        forced_option_idx: int | None = None,
        forced_round_idx: int | None = None,
    ) -> list[FoundPath]:
        """Busca por feixe preservando diversidade entre famílias estruturais."""
        init_state = tuple(
            next(i for i, o in enumerate(dec.options) if o.id == dec.initial_option_id)
            for dec in scenario.decisions
        )
        init_locks = tuple(dec.initial_lock_through_round for dec in scenario.decisions)

        # Cada nó: (prioridade_saldo_nota, soma_notas, saldo, estado, travas, histórico).
        Node = tuple[
            float,
            float,
            float,
            tuple[int, ...],
            tuple[int, ...],
            tuple[tuple[int, ...], ...],
        ]
        frontier: list[Node] = [(0.0, 0.0, 0.0, init_state, init_locks, ())]

        # Pré-filtra os estados mais promissores por rodada (incluindo o forçado quando houver).
        n_states = len(all_states)
        for r_idx, rnd in enumerate(scenario.rounds):
            rows = round_table[r_idx]
            # Ordena por nota base e um leve bônus de economia para não perder caminhos de caixa.
            ranked = sorted(
                range(n_states),
                key=lambda s_i: (rows[s_i][0], rows[s_i][2]),
                reverse=True,
            )
            candidates = ranked[: min(n_states, 600)]
            if (
                forced_round_idx == r_idx
                and forced_decision_idx is not None
                and forced_option_idx is not None
            ):
                candidates = [
                    s_i
                    for s_i in range(n_states)
                    if all_states[s_i][forced_decision_idx] == forced_option_idx
                ]
                candidates.sort(key=lambda s_i: (rows[s_i][0], rows[s_i][2]), reverse=True)
                candidates = candidates[: min(len(candidates), 400)]

            next_nodes: list[Node] = []
            for _, score_sum, cash, state, locks, history in frontier:
                for s_i in candidates:
                    new_state = all_states[s_i]
                    ok, effort, next_locks = BalanceSolver._transition_cost(
                        scenario=scenario,
                        prev_state=state,
                        prev_locks=locks,
                        new_state=new_state,
                        round_number=rnd.number,
                        data_level=rnd.data_level,
                    )
                    if not ok or effort > rnd.effort_limit:
                        continue
                    base_score, monthly_cost, cash_delta = rows[s_i]
                    actual_score = BalanceSolver._score_with_cash(
                        scenario, r_idx, new_state, cash, base_score, monthly_cost
                    )
                    new_cash = cash + cash_delta
                    new_sum = score_sum + actual_score
                    # Heurística leve: nota acumulada + pequeno peso de caixa em rodadas futuras.
                    prio = new_sum + 0.0002 * new_cash
                    next_nodes.append(
                        (prio, new_sum, new_cash, new_state, next_locks, (*history, new_state))
                    )

            if not next_nodes:
                return []

            if r_idx == len(scenario.rounds) - 1:
                # Mantém todos os melhores distintos na última rodada para achar famílias A+.
                by_sig: dict[tuple[int, ...], Node] = {}
                for node in next_nodes:
                    sig = tuple(node[3][i] for i in structural_idx)
                    prev = by_sig.get(sig)
                    if prev is None or node[1] > prev[1]:
                        by_sig[sig] = node
                frontier = sorted(by_sig.values(), key=lambda n: n[1], reverse=True)
                break

            # Poda mantendo os melhores por assinatura estrutural + feixe global.
            by_family: dict[tuple[int, ...], list[Node]] = {}
            for node in next_nodes:
                sig = tuple(node[3][i] for i in structural_idx)
                by_family.setdefault(sig, []).append(node)
            kept: list[Node] = []
            seen: set[tuple[tuple[int, ...], tuple[int, ...], float]] = set()
            for fam_nodes in by_family.values():
                fam_nodes.sort(key=lambda n: n[0], reverse=True)
                for node in fam_nodes[:beam_per_family]:
                    key = (node[3], node[4], round(node[2], -2))
                    if key not in seen:
                        seen.add(key)
                        kept.append(node)
            kept.sort(key=lambda n: n[0], reverse=True)
            frontier = kept[:global_beam]

        results: list[FoundPath] = []
        n_rounds = len(scenario.rounds)
        for node in frontier:
            avg_score = round(node[1] / n_rounds, 1)
            struct_sig = tuple(tuple(st[i] for i in structural_idx) for st in node[5])
            results.append(
                FoundPath(
                    score=avg_score, choices_by_round=node[5], structural_signature=struct_sig
                )
            )
        results.sort(key=lambda p: p.score, reverse=True)
        return results

    @staticmethod
    def _structural_diff_count(
        path_a: FoundPath, path_b: FoundPath, structural_idx: list[int]
    ) -> int:
        """Conta em quantas decisões estruturais dois caminhos diferem em alguma rodada."""
        diff = 0
        for pos in range(len(structural_idx)):
            col_a = tuple(sig[pos] for sig in path_a.structural_signature)
            col_b = tuple(sig[pos] for sig in path_b.structural_signature)
            if col_a != col_b:
                diff += 1
        return diff

    @staticmethod
    def _find_trap(
        scenario: ScenarioDef,
        all_states: list[tuple[int, ...]],
        round_table: list[list[tuple[float, float, float]]],
        structural_idx: list[int],
    ) -> tuple[str, str, int, int, float] | None:
        """Detecta uma opção com contrato ou custo de saída que é boa numa rodada e cara depois."""
        # Verifica opções que criam trava de contrato (`contract_rounds >= 2`) ou alto custo
        # de migração de saída e compara sua nota local na rodada r vs perda forçada em r+1.
        init_state = tuple(
            next(i for i, o in enumerate(dec.options) if o.id == dec.initial_option_id)
            for dec in scenario.decisions
        )
        for dec_i, dec in enumerate(scenario.decisions):
            for opt_i, opt in enumerate(dec.options):
                if opt.contract_rounds < 2 and opt.effort_to_adopt < 3:
                    continue
                for r_idx in range(len(scenario.rounds) - 1):
                    # Procura estado válido na rodada r com essa opção com boa nota (>= 75).
                    best_with = max(
                        (
                            (round_table[r_idx][s_i][0], all_states[s_i])
                            for s_i in range(len(all_states))
                            if all_states[s_i][dec_i] == opt_i
                        ),
                        key=lambda x: x[0],
                        default=None,
                    )
                    if best_with is None or best_with[0] < 75.0:
                        continue
                    score_r1, state_r1 = best_with
                    # Confere se o estado é alcançável a partir do estado inicial ou anterior.
                    if r_idx == 0:
                        ok, eff, locks = BalanceSolver._transition_cost(
                            scenario,
                            init_state,
                            tuple(d.initial_lock_through_round for d in scenario.decisions),
                            state_r1,
                            scenario.rounds[0].number,
                            scenario.rounds[0].data_level,
                        )
                        if not ok or eff > scenario.rounds[0].effort_limit:
                            continue
                    # Na rodada r+1, mantendo a opção (trava), qual o melhor alcançável?
                    next_rnd = scenario.rounds[r_idx + 1]
                    best_locked_next = max(
                        (
                            round_table[r_idx + 1][s_i][0]
                            for s_i in range(len(all_states))
                            if all_states[s_i][dec_i] == opt_i
                        ),
                        default=0.0,
                    )
                    best_free_next = max(
                        (round_table[r_idx + 1][s_i][0] for s_i in range(len(all_states))),
                        default=0.0,
                    )
                    penalty = round(best_free_next - best_locked_next, 1)
                    if opt.contract_rounds >= 2 and penalty >= 10.0 and score_r1 >= 75.0:
                        return (
                            dec.id,
                            opt.id,
                            scenario.rounds[r_idx].number,
                            next_rnd.number,
                            penalty,
                        )
        # Fallback: checa esforço de migração elevado depois (mesmo sem trava de contrato).
        for dec_i, dec in enumerate(scenario.decisions):
            for opt_i, opt in enumerate(dec.options):
                if opt.effort_to_adopt == 0 and opt.effort_per_data_level == 0:
                    continue
                for r_idx in range(len(scenario.rounds) - 1):
                    r1_score = max(
                        (
                            round_table[r_idx][s_i][0]
                            for s_i in range(len(all_states))
                            if all_states[s_i][dec_i] == opt_i
                        ),
                        default=0.0,
                    )
                    if r1_score < 75.0:
                        continue
                    r2_stay = max(
                        (
                            round_table[r_idx + 1][s_i][0]
                            for s_i in range(len(all_states))
                            if all_states[s_i][dec_i] == opt_i
                        ),
                        default=0.0,
                    )
                    r2_free = max(
                        (round_table[r_idx + 1][s_i][0] for s_i in range(len(all_states))),
                        default=0.0,
                    )
                    penalty = round(r2_free - r2_stay, 1)
                    if penalty >= 12.0:
                        return (
                            dec.id,
                            opt.id,
                            scenario.rounds[r_idx].number,
                            scenario.rounds[r_idx + 1].number,
                            penalty,
                        )
        return None

    @staticmethod
    def analyze(scenario: ScenarioDef, gabarito: GabaritoDef) -> BalanceReport:
        """Executa toda a auditoria de balanceamento de um cenário."""
        ranges = [range(len(dec.options)) for dec in scenario.decisions]
        all_states = list(product(*ranges))
        round_table = BalanceSolver._precompute_round_table(scenario, all_states)
        structural_idx = BalanceSolver._structural_indices(scenario, gabarito)

        # Baselines obrigatórios (ignorando limite de esforço caso uma linha de base fixe opções).
        init_state = tuple(
            next(i for i, o in enumerate(dec.options) if o.id == dec.initial_option_id)
            for dec in scenario.decisions
        )
        first_state = tuple(0 for _ in scenario.decisions)
        max_state = tuple(
            max(range(len(dec.options)), key=lambda i: dec.options[i].monthly_cost)
            for dec in scenario.decisions
        )
        n_rounds = len(scenario.rounds)
        do_nothing_score, _, _ = BalanceSolver._simulate_sequence(
            scenario, tuple(init_state for _ in range(n_rounds)), enforce_rules=False
        )
        all_first_score, _, _ = BalanceSolver._simulate_sequence(
            scenario, tuple(first_state for _ in range(n_rounds)), enforce_rules=False
        )
        buy_max_score, _, _ = BalanceSolver._simulate_sequence(
            scenario, tuple(max_state for _ in range(n_rounds)), enforce_rules=False
        )

        paths = BalanceSolver._beam_search(scenario, all_states, round_table, structural_idx)
        a_paths = [p for p in paths if p.score >= 75.0]
        # Conta famílias distintas pela assinatura estrutural da rodada final.
        family_counts: dict[str, int] = {}
        for p in a_paths:
            key = ",".join(
                f"{scenario.decisions[idx].options[p.structural_signature[-1][pos]].id}"
                for pos, idx in enumerate(structural_idx)
            )
            family_counts[key] = family_counts.get(key, 0) + 1

        distinct_pair: tuple[FoundPath, FoundPath] | None = None
        for i in range(len(a_paths)):
            for j in range(i + 1, len(a_paths)):
                if (
                    BalanceSolver._structural_diff_count(a_paths[i], a_paths[j], structural_idx)
                    >= 2
                ):
                    distinct_pair = (a_paths[i], a_paths[j])
                    break
            if distinct_pair is not None:
                break

        # Opções úteis e opções sempre obrigatórias.
        justified = {
            (item.decision_id, item.option_id) for item in gabarito.justified_mandatory_options
        }
        useless: list[tuple[str, str]] = []
        always_mandatory: list[tuple[str, str]] = []

        for dec_i, dec in enumerate(scenario.decisions):
            for opt_i, opt in enumerate(dec.options):
                used_in_a = any(st[dec_i] == opt_i for p in a_paths for st in p.choices_by_round)
                if not used_in_a:
                    # Busca direcionada forçando a opção em alguma rodada.
                    found_for_opt = False
                    for r_idx in range(n_rounds):
                        forced_paths = BalanceSolver._beam_search(
                            scenario,
                            all_states,
                            round_table,
                            structural_idx,
                            beam_per_family=3,
                            global_beam=80,
                            forced_decision_idx=dec_i,
                            forced_option_idx=opt_i,
                            forced_round_idx=r_idx,
                        )
                        if forced_paths and forced_paths[0].score >= 75.0:
                            found_for_opt = True
                            break
                    if not found_for_opt:
                        useless.append((dec.id, opt.id))

                # Checa se a opção aparece em *todas* as rodadas de *todos* os caminhos A+.
                if (dec.id, opt.id) in justified:
                    continue
                if a_paths and all(
                    all(st[dec_i] == opt_i for st in p.choices_by_round) for p in a_paths
                ):
                    # Tenta achar um caminho A+ que não use essa opção em pelo menos uma rodada.
                    avoided = False
                    for alt_opt_i in range(len(dec.options)):
                        if alt_opt_i == opt_i:
                            continue
                        for r_idx in range(n_rounds):
                            forced_alt = BalanceSolver._beam_search(
                                scenario,
                                all_states,
                                round_table,
                                structural_idx,
                                beam_per_family=3,
                                global_beam=60,
                                forced_decision_idx=dec_i,
                                forced_option_idx=alt_opt_i,
                                forced_round_idx=r_idx,
                            )
                            if forced_alt and forced_alt[0].score >= 75.0:
                                avoided = True
                                break
                        if avoided:
                            break
                    if not avoided:
                        always_mandatory.append((dec.id, opt.id))

        trap = BalanceSolver._find_trap(scenario, all_states, round_table, structural_idx)

        return BalanceReport(
            scenario_id=scenario.id,
            state_space_per_round=len(all_states),
            best_score=paths[0].score if paths else 0.0,
            do_nothing_score=do_nothing_score,
            all_first_score=all_first_score,
            buy_max_score=buy_max_score,
            a_family_count=len(family_counts),
            distinct_a_pair=distinct_pair,
            useless_options=useless,
            always_mandatory_options=always_mandatory,
            trap_found=trap,
            family_counts=family_counts,
        )
