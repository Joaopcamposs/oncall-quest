"""Busca automática e políticas de referência para auditar o balanceamento de cada cenário."""

import random
from dataclasses import dataclass
from itertools import product

from oncall_arch.backend.domain.scenario import GabaritoDef, RequirementKind, ScenarioDef
from oncall_arch.backend.services.engine import ContractCommitment, SimulationEngine


@dataclass(frozen=True, slots=True)
class FoundPath:
    """Caminho completo encontrado pela busca com sua nota final e escolhas."""

    score: float
    choices_by_round: tuple[tuple[int, ...], ...]
    structural_signature: tuple[tuple[int, ...], ...]


@dataclass(frozen=True, slots=True)
class BalanceReport:
    """Resumo verificável do balanceamento de um cenário com todas as políticas."""

    scenario_id: str
    state_space_per_round: int
    best_score: float
    round_one_do_nothing_score: float
    policy_scores: dict[str, float]
    random_median_500: float
    greedy_gap_below_best: float
    r2_from_r1_initial_best: float
    a_family_count: int
    s_family_count: int
    distinct_a_pair: tuple[FoundPath, FoundPath] | None
    distinct_s_pair: tuple[FoundPath, FoundPath] | None
    useless_options: list[tuple[str, str]]
    always_mandatory_options: list[tuple[str, str]]
    trap_found: tuple[str, str, int, int, float] | None
    family_counts: dict[str, int]


class BalanceSolver:
    """Audita políticas mecânicas, gulosa, aleatórias e estima o melhor caminho.

    Importante: a busca por feixe é heurística e entrega um **limite inferior** do ótimo global
    (um jogador pode ocasionalmente achar algo acima do valor reportado caso o feixe pode um
    caminho raro). O feixe é mantido largo para estabilizar o resultado nos cenários atuais.
    """

    @staticmethod
    def _state_choices(scenario: ScenarioDef, state: tuple[int, ...]) -> dict[str, str]:
        """Converte tupla de índices em mapa `decision_id -> option_id`."""
        return {
            dec.id: dec.options[idx].id for dec, idx in zip(scenario.decisions, state, strict=True)
        }

    @staticmethod
    def _precompute_round_table(
        scenario: ScenarioDef,
        all_states: list[tuple[int, ...]],
    ) -> list[list[tuple[float, float, float, float]]]:
        """Pré-calcula `(nota_base, nota_sem_custo, custo_calc, saldo_delta)` por rodada."""
        initial = scenario.initial_choices()
        table: list[list[tuple[float, float, float, float]]] = []
        for rnd in scenario.rounds:
            cost_weight = sum(
                r.weight for r in rnd.requirements if r.kind == RequirementKind.COST_MAX
            )
            non_cost_weight = 100.0 - cost_weight
            round_rows: list[tuple[float, float, float, float]] = []
            for state in all_states:
                choices = BalanceSolver._state_choices(scenario, state)
                sim = SimulationEngine.simulate(
                    scenario=scenario,
                    round_def=rnd,
                    choices=choices,
                    current_choices=initial,
                    current_locks={},
                    cash_balance_before=0.0,
                    current_commitments={},
                )
                cost_pts = sum(
                    r.earned_points for r in sim.requirements if r.kind == RequirementKind.COST_MAX
                )
                tech_score = (
                    ((sim.raw_score - cost_pts) / non_cost_weight) * 100.0
                    if non_cost_weight > 0
                    else sim.raw_score
                )
                round_rows.append(
                    (sim.score, round(tech_score, 1), sim.calculated_cost, sim.cash_delta)
                )
            table.append(round_rows)
        return table

    @staticmethod
    def _structural_indices(scenario: ScenarioDef, gabarito: GabaritoDef) -> list[int]:
        """Índices das decisões marcadas como estruturais."""
        if gabarito.structural_decision_ids:
            wanted = set(gabarito.structural_decision_ids)
            return [i for i, d in enumerate(scenario.decisions) if d.id in wanted]
        return [i for i, d in enumerate(scenario.decisions) if d.structural]

    @staticmethod
    def _run_stepwise_policy(
        scenario: ScenarioDef,
        target_for_round: list[dict[str, str]],
        order_reversed: bool = False,
        fulfill_tags: bool = False,
    ) -> float:
        """Executa uma política mecânica tentando aplicar as escolhas alvo dentro das regras."""
        cur_choices = scenario.initial_choices()
        cur_locks = scenario.initial_locks()
        cur_commitments: dict[str, ContractCommitment] = {}
        cash = 0.0
        scores: list[float] = []

        dec_order = (
            list(reversed(scenario.decisions)) if order_reversed else list(scenario.decisions)
        )
        for rnd, target_map in zip(scenario.rounds, target_for_round, strict=True):
            cur_choices, cur_locks, cur_commitments, _ = SimulationEngine.advance_round_state(
                scenario, rnd.number, cur_choices, cur_locks, cur_commitments
            )
            chosen = dict(cur_choices)

            if fulfill_tags:
                req_tags = {
                    r.required_tag
                    for r in rnd.requirements
                    if r.kind == RequirementKind.BOOLEAN_TAG and r.required_tag is not None
                }
                forb_tags = {
                    r.forbidden_tag
                    for r in rnd.requirements
                    if r.kind == RequirementKind.BOOLEAN_TAG and r.forbidden_tag is not None
                }
                for dec in dec_order:
                    if cur_locks.get(dec.id, 0) >= rnd.number:
                        continue
                    cur_opt = scenario.option_for(dec.id, chosen[dec.id])
                    if any(t in forb_tags for t in cur_opt.tags):
                        for opt in dec.options:
                            if not any(t in forb_tags for t in opt.tags):
                                trial = dict(chosen)
                                trial[dec.id] = opt.id
                                if SimulationEngine.quote(
                                    scenario,
                                    rnd,
                                    cur_choices,
                                    cur_locks,
                                    cash,
                                    trial,
                                    cur_commitments,
                                ).is_valid:
                                    chosen = trial
                                    break
                for tag in sorted(req_tags):
                    active_now = {
                        t
                        for d in scenario.decisions
                        for t in scenario.option_for(d.id, chosen[d.id]).tags
                    }
                    if tag in active_now:
                        continue
                    for dec in dec_order:
                        if cur_locks.get(dec.id, 0) >= rnd.number:
                            continue
                        candidate = next(
                            (
                                o
                                for o in dec.options
                                if tag in o.tags and not any(t in forb_tags for t in o.tags)
                            ),
                            None,
                        )
                        if candidate is None:
                            continue
                        trial = dict(chosen)
                        trial[dec.id] = candidate.id
                        if SimulationEngine.quote(
                            scenario, rnd, cur_choices, cur_locks, cash, trial, cur_commitments
                        ).is_valid:
                            chosen = trial
                            break

            for dec in dec_order:
                want = target_map[dec.id]
                if chosen[dec.id] == want:
                    continue
                if cur_locks.get(dec.id, 0) >= rnd.number:
                    continue
                if fulfill_tags:
                    cur_opt = scenario.option_for(dec.id, chosen[dec.id])
                    want_opt = scenario.option_for(dec.id, want)
                    forb_tags = {
                        r.forbidden_tag
                        for r in rnd.requirements
                        if r.kind == RequirementKind.BOOLEAN_TAG and r.forbidden_tag is not None
                    }
                    req_tags = {
                        r.required_tag
                        for r in rnd.requirements
                        if r.kind == RequirementKind.BOOLEAN_TAG and r.required_tag is not None
                    }
                    if any(t in forb_tags for t in want_opt.tags):
                        continue
                    if any(t in req_tags for t in cur_opt.tags) and not any(
                        t in req_tags for t in want_opt.tags
                    ):
                        continue
                trial = dict(chosen)
                trial[dec.id] = want
                if SimulationEngine.quote(
                    scenario, rnd, cur_choices, cur_locks, cash, trial, cur_commitments
                ).is_valid:
                    chosen = trial

            sim = SimulationEngine.simulate(
                scenario, rnd, chosen, cur_choices, cur_locks, cash, cur_commitments
            )
            scores.append(sim.score)
            cur_choices = chosen
            cur_locks = sim.new_locks
            cur_commitments = sim.new_commitments
            cash = sim.cash_balance_after
        return round(sum(scores) / len(scores), 1)

    @staticmethod
    def _run_greedy_immediate(
        scenario: ScenarioDef,
        all_states: list[tuple[int, ...]],
        round_table: list[list[tuple[float, float, float, float]]],
        ignore_cost: bool = False,
    ) -> float:
        """Política gulosa da rodada atual (opcionalmente ignorando requisitos de custo)."""
        cur_choices = scenario.initial_choices()
        cur_locks = scenario.initial_locks()
        cur_commitments: dict[str, ContractCommitment] = {}
        cash = 0.0
        scores: list[float] = []

        for r_idx, rnd in enumerate(scenario.rounds):
            cur_choices, cur_locks, cur_commitments, _ = SimulationEngine.advance_round_state(
                scenario, rnd.number, cur_choices, cur_locks, cur_commitments
            )
            rows = round_table[r_idx]
            score_col = 1 if ignore_cost else 0
            cur_state = tuple(
                next(i for i, o in enumerate(d.options) if o.id == cur_choices[d.id])
                for d in scenario.decisions
            )
            ranked_indices = sorted(
                range(len(all_states)),
                key=lambda s_i: (rows[s_i][score_col], rows[s_i][3]),
                reverse=True,
            )[:500]
            cur_idx = all_states.index(cur_state)
            if cur_idx not in ranked_indices:
                ranked_indices.append(cur_idx)
            best_sim = None
            best_metric = (-1.0, -1e12)
            best_choice = cur_choices
            for s_i in ranked_indices:
                cand = BalanceSolver._state_choices(scenario, all_states[s_i])
                q = SimulationEngine.quote(
                    scenario, rnd, cur_choices, cur_locks, cash, cand, cur_commitments
                )
                if not q.is_valid:
                    continue
                sim = SimulationEngine.simulate(
                    scenario, rnd, cand, cur_choices, cur_locks, cash, cur_commitments
                )
                if ignore_cost:
                    cost_pts = sum(
                        r.earned_points
                        for r in sim.requirements
                        if r.kind == RequirementKind.COST_MAX
                    )
                    # Maximiza nota técnica (com preferência por menor contrato / maior custo).
                    metric = (round(sim.raw_score - cost_pts, 1), sim.calculated_cost)
                else:
                    metric = (sim.score, sim.cash_delta)
                if best_sim is None or metric > best_metric:
                    best_sim = sim
                    best_metric = metric
                    best_choice = cand
            assert best_sim is not None
            scores.append(best_sim.score)
            cur_choices = best_choice
            cur_locks = best_sim.new_locks
            cur_commitments = best_sim.new_commitments
            cash = best_sim.cash_balance_after
        return round(sum(scores) / len(scores), 1)

    @staticmethod
    def _run_random_median(scenario: ScenarioDef, runs: int = 500, seed: int = 20261225) -> float:
        """Mediana de 500 partidas aleatórias válidas com semente fixa."""
        rng = random.Random(seed)
        results: list[float] = []
        for _ in range(runs):
            cur_choices = scenario.initial_choices()
            cur_locks = scenario.initial_locks()
            cur_commitments: dict[str, ContractCommitment] = {}
            cash = 0.0
            scores: list[float] = []
            for rnd in scenario.rounds:
                cur_choices, cur_locks, cur_commitments, _ = SimulationEngine.advance_round_state(
                    scenario, rnd.number, cur_choices, cur_locks, cur_commitments
                )
                chosen = dict(cur_choices)
                n_moves = rng.randint(0, len(scenario.decisions))
                decs = list(scenario.decisions)
                rng.shuffle(decs)
                for dec in decs[:n_moves]:
                    if cur_locks.get(dec.id, 0) >= rnd.number:
                        continue
                    opt = rng.choice(dec.options)
                    if opt.id == chosen[dec.id]:
                        continue
                    trial = dict(chosen)
                    trial[dec.id] = opt.id
                    if SimulationEngine.quote(
                        scenario, rnd, cur_choices, cur_locks, cash, trial, cur_commitments
                    ).is_valid:
                        chosen = trial
                sim = SimulationEngine.simulate(
                    scenario, rnd, chosen, cur_choices, cur_locks, cash, cur_commitments
                )
                scores.append(sim.score)
                cur_choices = chosen
                cur_locks = sim.new_locks
                cur_commitments = sim.new_commitments
                cash = sim.cash_balance_after
            results.append(round(sum(scores) / len(scores), 1))
        results.sort()
        mid = len(results) // 2
        if len(results) % 2 == 1:
            return results[mid]
        return round((results[mid - 1] + results[mid]) / 2.0, 1)

    @staticmethod
    def _run_min_cost_policy(scenario: ScenarioDef) -> float:
        """Política que minimiza o custo mensal dentro das regras da rodada."""
        cur_choices = scenario.initial_choices()
        cur_locks = scenario.initial_locks()
        cur_commitments: dict[str, ContractCommitment] = {}
        cash = 0.0
        scores: list[float] = []
        for rnd in scenario.rounds:
            cur_choices, cur_locks, cur_commitments, _ = SimulationEngine.advance_round_state(
                scenario, rnd.number, cur_choices, cur_locks, cur_commitments
            )
            chosen = dict(cur_choices)
            for dec in scenario.decisions:
                if cur_locks.get(dec.id, 0) >= rnd.number:
                    continue
                cheapest = min(dec.options, key=lambda o: o.monthly_cost)
                trial = dict(chosen)
                trial[dec.id] = cheapest.id
                if SimulationEngine.quote(
                    scenario, rnd, cur_choices, cur_locks, cash, trial, cur_commitments
                ).is_valid:
                    chosen = trial
            sim = SimulationEngine.simulate(
                scenario, rnd, chosen, cur_choices, cur_locks, cash, cur_commitments
            )
            scores.append(sim.score)
            cur_choices = chosen
            cur_locks = sim.new_locks
            cur_commitments = sim.new_commitments
            cash = sim.cash_balance_after
        return round(sum(scores) / len(scores), 1)

    @staticmethod
    def _beam_search(
        scenario: ScenarioDef,
        all_states: list[tuple[int, ...]],
        round_table: list[list[tuple[float, float, float, float]]],
        structural_idx: list[int],
        beam_per_family: int = 3,
        global_beam: int = 280,
        forced_decision_idx: int | None = None,
        forced_option_idx: int | None = None,
        forced_round_idx: int | None = None,
    ) -> list[FoundPath]:
        """Busca por feixe com expiração, piso, teto de base descontável e limite de prazo.

        Devolve um limite inferior do ótimo global.
        """
        init_choices = scenario.initial_choices()
        init_locks = scenario.initial_locks()
        init_state = tuple(
            next(i for i, o in enumerate(dec.options) if o.id == init_choices[dec.id])
            for dec in scenario.decisions
        )

        # Nó: (prioridade, soma_notas, saldo, estado, travas, compromissos, histórico).
        CommTuple = tuple[tuple[str, float, float], ...]
        Node = tuple[
            float,
            float,
            float,
            tuple[int, ...],
            tuple[int, ...],
            CommTuple,
            tuple[tuple[int, ...], ...],
        ]
        init_locks_t = tuple(init_locks.get(d.id, 0) for d in scenario.decisions)
        frontier: list[Node] = [(0.0, 0.0, 0.0, init_state, init_locks_t, (), ())]

        n_states = len(all_states)
        n_rounds = len(scenario.rounds)
        for r_idx, rnd in enumerate(scenario.rounds):
            rows = round_table[r_idx]
            ranked = sorted(
                range(n_states),
                key=lambda s_i: (rows[s_i][0], rows[s_i][3]),
                reverse=True,
            )
            candidates = ranked[: min(n_states, 650)]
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
                candidates.sort(key=lambda s_i: (rows[s_i][0], rows[s_i][3]), reverse=True)
                candidates = candidates[: min(len(candidates), 400)]

            next_nodes: list[Node] = []
            for _, score_sum, cash, prev_state, prev_locks_t, prev_comm_t, history in frontier:
                prev_choices = BalanceSolver._state_choices(scenario, prev_state)
                prev_locks_d = {
                    dec.id: prev_locks_t[i]
                    for i, dec in enumerate(scenario.decisions)
                    if prev_locks_t[i] > 0
                }
                prev_comm_d = {
                    k: ContractCommitment(floor=fl, discountable_cap=cap)
                    for k, fl, cap in prev_comm_t
                }
                cur_choices, cur_locks, cur_comm, _ = SimulationEngine.advance_round_state(
                    scenario, rnd.number, prev_choices, prev_locks_d, prev_comm_d
                )
                for s_i in candidates:
                    new_state = all_states[s_i]
                    chosen = BalanceSolver._state_choices(scenario, new_state)
                    ok = True
                    eff = 0
                    for dec_i, dec in enumerate(scenario.decisions):
                        prev_id = cur_choices[dec.id]
                        new_id = chosen[dec.id]
                        if prev_id != new_id:
                            if cur_locks.get(dec.id, 0) >= rnd.number:
                                ok = False
                                break
                            opt = dec.options[new_state[dec_i]]
                            if opt.contract_rounds > 1 and (
                                rnd.number + opt.contract_rounds - 1 > n_rounds
                            ):
                                ok = False
                                break
                            base = opt.transition_effort.get(prev_id, opt.effort_to_adopt)
                            eff += base + opt.effort_per_data_level * rnd.data_level
                            if eff > rnd.effort_limit:
                                ok = False
                                break
                    if not ok:
                        continue
                    sim = SimulationEngine.simulate(
                        scenario, rnd, chosen, cur_choices, cur_locks, cash, cur_comm
                    )
                    new_sum = score_sum + sim.score
                    new_locks_t = tuple(sim.new_locks.get(d.id, 0) for d in scenario.decisions)
                    new_comm_t: CommTuple = tuple(
                        sorted(
                            (k, v.floor, v.discountable_cap) for k, v in sim.new_commitments.items()
                        )
                    )
                    prio = new_sum + 0.0001 * sim.cash_balance_after
                    next_nodes.append(
                        (
                            prio,
                            new_sum,
                            sim.cash_balance_after,
                            new_state,
                            new_locks_t,
                            new_comm_t,
                            (*history, new_state),
                        )
                    )

            if not next_nodes:
                return []

            if r_idx == n_rounds - 1:
                by_sig: dict[tuple[int, ...], Node] = {}
                for node in next_nodes:
                    sig = tuple(node[3][i] for i in structural_idx)
                    prev = by_sig.get(sig)
                    if prev is None or node[1] > prev[1]:
                        by_sig[sig] = node
                frontier = sorted(by_sig.values(), key=lambda n: n[1], reverse=True)
                break

            by_family: dict[tuple[int, ...], list[Node]] = {}
            for node in next_nodes:
                lock_sig = tuple(1 if v >= rnd.number else 0 for v in node[4])
                sig = (*tuple(node[3][i] for i in structural_idx), *lock_sig)
                by_family.setdefault(sig, []).append(node)
            kept: list[Node] = []
            seen: set[tuple[tuple[int, ...], tuple[int, ...], CommTuple, float]] = set()
            for fam_nodes in by_family.values():
                fam_nodes.sort(key=lambda n: n[0], reverse=True)
                for node in fam_nodes[:beam_per_family]:
                    key = (node[3], node[4], node[5], round(node[2], -2))
                    if key not in seen:
                        seen.add(key)
                        kept.append(node)
            kept.sort(key=lambda n: n[0], reverse=True)
            unlocked = [n for n in kept if not any(v >= rnd.number for v in n[4])]
            locked = [n for n in kept if any(v >= rnd.number for v in n[4])]
            half = global_beam // 2
            frontier = (unlocked[:half] + locked[:half])[:global_beam]
            if len(frontier) < global_beam:
                used = {id(n) for n in frontier}
                frontier.extend(
                    [n for n in kept if id(n) not in used][: global_beam - len(frontier)]
                )

        results: list[FoundPath] = []
        for node in frontier:
            avg_score = round(node[1] / n_rounds, 1)
            struct_sig = tuple(tuple(st[i] for i in structural_idx) for st in node[6])
            results.append(
                FoundPath(
                    score=avg_score,
                    choices_by_round=node[6],
                    structural_signature=struct_sig,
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
        round_table: list[list[tuple[float, float, float, float]]],
    ) -> tuple[str, str, int, int, float] | None:
        """Encontra decisão com contrato ou alto esforço boa cedo que cobra preço depois."""
        n_rounds = len(scenario.rounds)
        for dec_i, dec in enumerate(scenario.decisions):
            for opt_i, opt in enumerate(dec.options):
                if opt.contract_rounds < 2:
                    continue
                for r_idx in range(n_rounds - 1):
                    if scenario.rounds[r_idx].number + opt.contract_rounds - 1 > n_rounds:
                        continue
                    r1_best = max(
                        (
                            round_table[r_idx][s_i][0]
                            for s_i in range(len(all_states))
                            if all_states[s_i][dec_i] == opt_i
                        ),
                        default=0.0,
                    )
                    if r1_best < 75.0:
                        continue
                    next_rnd = scenario.rounds[r_idx + 1]
                    r1_best_state = max(
                        (s_i for s_i in range(len(all_states)) if all_states[s_i][dec_i] == opt_i),
                        key=lambda s_i: round_table[r_idx][s_i][0],
                    )
                    r1_choices = BalanceSolver._state_choices(scenario, all_states[r1_best_state])
                    locks, comms = SimulationEngine.compute_locks_and_commitments(
                        scenario,
                        scenario.rounds[r_idx].number,
                        scenario.initial_choices(),
                        {},
                        {},
                        r1_choices,
                    )
                    r2_locked_best = 0.0
                    for s_i in sorted(
                        range(len(all_states)),
                        key=lambda x: round_table[r_idx + 1][x][0],
                        reverse=True,
                    )[:250]:
                        cand = BalanceSolver._state_choices(scenario, all_states[s_i])
                        if cand[dec.id] != opt.id:
                            continue
                        sim_next = SimulationEngine.simulate(
                            scenario, next_rnd, cand, r1_choices, locks, 0.0, comms
                        )
                        if sim_next.score > r2_locked_best:
                            r2_locked_best = sim_next.score
                    r2_free_best = max(
                        (round_table[r_idx + 1][s_i][0] for s_i in range(len(all_states))),
                        default=0.0,
                    )
                    penalty = round(r2_free_best - r2_locked_best, 1)
                    if penalty >= 10.0:
                        return (
                            dec.id,
                            opt.id,
                            scenario.rounds[r_idx].number,
                            next_rnd.number,
                            penalty,
                        )
        return None

    @staticmethod
    def _best_round_two_from_initial_r1(
        scenario: ScenarioDef, all_states: list[tuple[int, ...]]
    ) -> float:
        """Melhor nota alcançável na rodada 2 saindo do estado inicial."""
        if len(scenario.rounds) < 2:
            return 100.0
        r2 = scenario.rounds[1]
        init = scenario.initial_choices()
        best = 0.0
        for st in all_states:
            cand = BalanceSolver._state_choices(scenario, st)
            if not SimulationEngine.quote(scenario, r2, init, {}, 0.0, cand, {}).is_valid:
                continue
            sim = SimulationEngine.simulate(scenario, r2, cand, init, {}, 0.0, {})
            if sim.score > best:
                best = sim.score
        return best

    @staticmethod
    def analyze(scenario: ScenarioDef, gabarito: GabaritoDef) -> BalanceReport:
        """Executa toda a auditoria de balanceamento de um cenário."""
        ranges = [range(len(dec.options)) for dec in scenario.decisions]
        all_states = list(product(*ranges))
        round_table = BalanceSolver._precompute_round_table(scenario, all_states)
        structural_idx = BalanceSolver._structural_indices(scenario, gabarito)

        init_choices = scenario.initial_choices()
        r1_do_nothing = SimulationEngine.simulate(
            scenario, scenario.rounds[0], init_choices, init_choices, {}, 0.0, {}
        ).score

        n_rounds = len(scenario.rounds)
        first_map = {d.id: d.options[0].id for d in scenario.decisions}
        mid_map = {d.id: d.options[len(d.options) // 2].id for d in scenario.decisions}
        max_map = {
            d.id: max(d.options, key=lambda o: o.monthly_cost).id for d in scenario.decisions
        }
        contract_opt = None
        contract_dec_id = None
        for d in scenario.decisions:
            best_c = min(d.options, key=lambda o: o.cost_multiplier)
            if best_c.cost_multiplier < 1.0:
                contract_dec_id = d.id
                contract_opt = best_c.id
                break
        contract_mid_map = dict(mid_map)
        contract_max_map = dict(max_map)
        if contract_dec_id is not None and contract_opt is not None:
            contract_mid_map[contract_dec_id] = contract_opt
            contract_max_map[contract_dec_id] = contract_opt

        policy_scores = {
            "do_nothing": BalanceSolver._run_stepwise_policy(scenario, [init_choices] * n_rounds),
            "all_first": BalanceSolver._run_stepwise_policy(scenario, [first_map] * n_rounds),
            "mid_top_down": BalanceSolver._run_stepwise_policy(
                scenario, [mid_map] * n_rounds, order_reversed=False
            ),
            "mid_bottom_up": BalanceSolver._run_stepwise_policy(
                scenario, [mid_map] * n_rounds, order_reversed=True
            ),
            "mid_plus_tags": BalanceSolver._run_stepwise_policy(
                scenario, [mid_map] * n_rounds, order_reversed=False, fulfill_tags=True
            ),
            "contract_plus_mid": BalanceSolver._run_stepwise_policy(
                scenario, [contract_mid_map] * n_rounds, order_reversed=True
            ),
            "contract_plus_max": BalanceSolver._run_stepwise_policy(
                scenario, [contract_max_map] * n_rounds, order_reversed=True
            ),
            "max_within_effort": BalanceSolver._run_stepwise_policy(
                scenario, [max_map] * n_rounds, order_reversed=False
            ),
            "min_cost": BalanceSolver._run_min_cost_policy(scenario),
            "min_effort": BalanceSolver._run_stepwise_policy(scenario, [init_choices] * n_rounds),
            "ignore_cost": BalanceSolver._run_greedy_immediate(
                scenario, all_states, round_table, ignore_cost=True
            ),
            "greedy_immediate": BalanceSolver._run_greedy_immediate(
                scenario, all_states, round_table, ignore_cost=False
            ),
        }
        random_median_500 = BalanceSolver._run_random_median(scenario, runs=500, seed=20261225)
        r2_from_r1_initial_best = BalanceSolver._best_round_two_from_initial_r1(
            scenario, all_states
        )

        paths = BalanceSolver._beam_search(scenario, all_states, round_table, structural_idx)
        best_score = paths[0].score if paths else 0.0
        a_paths = [p for p in paths if p.score >= 75.0]
        s_paths = [p for p in paths if p.score >= 90.0]
        family_counts: dict[str, int] = {}
        for p in a_paths:
            key = ",".join(
                scenario.decisions[idx].options[p.structural_signature[-1][pos]].id
                for pos, idx in enumerate(structural_idx)
            )
            family_counts[key] = family_counts.get(key, 0) + 1
        s_families = {
            ",".join(
                scenario.decisions[idx].options[p.structural_signature[-1][pos]].id
                for pos, idx in enumerate(structural_idx)
            )
            for p in s_paths
        }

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

        distinct_s_pair: tuple[FoundPath, FoundPath] | None = None
        for i in range(len(s_paths)):
            for j in range(i + 1, len(s_paths)):
                if (
                    BalanceSolver._structural_diff_count(s_paths[i], s_paths[j], structural_idx)
                    >= 2
                ):
                    distinct_s_pair = (s_paths[i], s_paths[j])
                    break
            if distinct_s_pair is not None:
                break

        justified = {
            (item.decision_id, item.option_id) for item in gabarito.justified_mandatory_options
        }
        useless: list[tuple[str, str]] = []
        always_mandatory: list[tuple[str, str]] = []

        for dec_i, dec in enumerate(scenario.decisions):
            for opt_i, opt in enumerate(dec.options):
                used_in_a = any(st[dec_i] == opt_i for p in a_paths for st in p.choices_by_round)
                if not used_in_a:
                    found_for_opt = False
                    for r_idx in range(n_rounds):
                        forced_paths = BalanceSolver._beam_search(
                            scenario,
                            all_states,
                            round_table,
                            structural_idx,
                            beam_per_family=2,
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

                if (dec.id, opt.id) in justified:
                    continue
                if a_paths and all(
                    all(st[dec_i] == opt_i for st in p.choices_by_round) for p in a_paths
                ):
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
                                beam_per_family=2,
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

        trap = BalanceSolver._find_trap(scenario, all_states, round_table)
        greedy_gap = round(best_score - policy_scores["greedy_immediate"], 1)

        return BalanceReport(
            scenario_id=scenario.id,
            state_space_per_round=len(all_states),
            best_score=best_score,
            round_one_do_nothing_score=r1_do_nothing,
            policy_scores=policy_scores,
            random_median_500=random_median_500,
            greedy_gap_below_best=greedy_gap,
            r2_from_r1_initial_best=r2_from_r1_initial_best,
            a_family_count=len(family_counts),
            s_family_count=len(s_families),
            distinct_a_pair=distinct_pair,
            distinct_s_pair=distinct_s_pair,
            useless_options=useless,
            always_mandatory_options=always_mandatory,
            trap_found=trap,
            family_counts=family_counts,
        )
