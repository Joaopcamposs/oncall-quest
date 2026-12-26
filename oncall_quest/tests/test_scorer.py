"""Corretor por rubrica: casamento de texto, pontuação, penalidades e notas."""

from pathlib import Path

from oncall_quest.backend.schemas import Grade
from oncall_quest.backend.services.scenario_loader import ScenarioLoader
from oncall_quest.backend.services.scorer import RubricScorer, TextMatcher

FIXTURES = Path(__file__).parent / "fixtures"
R1 = ScenarioLoader(FIXTURES).load("mini").rounds[0]
scorer = RubricScorer()


def hits(result):
    return {c.id for c in result.criteria if c.hit}


def test_normalize_accents_case_spaces():
    assert TextMatcher.normalize("  ÇONEXÕES   Esgotadas\n") == "conexoes esgotadas"


def test_and_between_groups_or_within():
    groups = [["a", "b"], ["c"]]
    assert TextMatcher.match_groups(groups, "xx b yy c")
    assert not TextMatcher.match_groups(groups, "a b")
    assert not TextMatcher.match_groups([], "anything")


def test_regex_alternative_and_accented_pattern_text():
    assert TextMatcher.match_groups(
        [["/pool.{0,10}cheio/"]], TextMatcher.normalize("o POOL estava cheio")
    )
    assert not TextMatcher.match_groups(
        [["/pool.{0,10}cheio/"]], "pool com muito texto no meio cheio"
    )


def test_accent_insensitive_substring():
    assert TextMatcher.match_groups([["conexões"]], TextMatcher.normalize("As conexoes caíram"))


def test_concept_and_question_scoping():
    r = scorer.score(R1, {"q1": "pool esgotado", "q2": "nada"}, set())
    assert "c-pool" not in hits(r)  # only looks at q2
    r = scorer.score(R1, {"q1": "x", "q2": "QueuePool esgotado"}, set())
    assert "c-pool" in hits(r)


def test_wildcard_searches_all_answers():
    r = scorer.score(R1, {"q1": "vejo os LOGS", "q2": ""}, set())
    assert "c-any" in hits(r)


def test_wildcard_keeps_a_boundary_between_answers():
    wildcard = next(c for c in R1.rubric if c.question_id in (None, "*") and c.match)
    clause = wildcard.model_copy(update={"match": [["/cpu[^.;]{0,40}tranquil/"]]})
    rnd = R1.model_copy(update={"rubric": [clause]})
    split = scorer.score(rnd, {"q1": "a CPU está em 100%", "q2": "fica tranquilo"}, set())
    assert hits(split) == set()
    same = scorer.score(rnd, {"q1": "a CPU está tranquila", "q2": "x"}, set())
    assert hits(same) == {clause.id}


def test_evidence_requires_all_artifacts():
    assert "e-open" not in hits(scorer.score(R1, {}, {"stack"}))
    assert "e-open" in hits(scorer.score(R1, {}, {"stack", "code", "dash"}))


def test_penalty_subtracts_and_floors_at_zero():
    r = scorer.score(R1, {"q2": "foi o cpu"}, set())
    assert r.score == 0  # -3 floored
    assert r.grade == Grade.C
    pen = next(c for c in r.criteria if c.id == "c-blame")
    assert pen.hit and pen.earned == -3 and pen.feedback == "CPU era pista falsa."


def test_penalty_offsets_points():
    r = scorer.score(R1, {"q1": "logs", "q2": "pool esgotado mas talvez cpu"}, {"stack", "code"})
    assert r.score == 4 + 2 + 2 - 3
    assert r.max == 8


def test_miss_feedback_and_full_score():
    r = scorer.score(R1, {"q1": "logs", "q2": "pool esgotado"}, {"stack", "code"})
    assert r.score == r.max == 8 and r.grade == Grade.S
    r = scorer.score(R1, {}, set())
    assert next(c for c in r.criteria if c.id == "c-pool").feedback == "Olhe o pool."


def test_missing_answer_is_ok():
    assert scorer.score(R1, {}, set()).score == 0


def test_grade_thresholds():
    assert RubricScorer.grade_for(9, 10) == Grade.S
    assert RubricScorer.grade_for(8.9, 10) == Grade.A
    assert RubricScorer.grade_for(7.5, 10) == Grade.A
    assert RubricScorer.grade_for(7.4, 10) == Grade.B
    assert RubricScorer.grade_for(5.5, 10) == Grade.B
    assert RubricScorer.grade_for(5.4, 10) == Grade.C
    assert RubricScorer.grade_for(-2, 10) == Grade.C


def graph_round():
    """Carrega a rodada em grafo da fixture `graph`."""
    return ScenarioLoader(FIXTURES).load("graph").rounds[0]


def test_graph_concept_reads_all_replies():
    rnd = graph_round()
    end_node = next(n for n in rnd.nodes if n.id == "n-end-good")
    # c-pool usa action_id="*", então lê tanto falas de choice quanto de reply separadas por " . "
    replies = [
        ("a-wait", "O pool"),
        ("a-status", "está esgotado"),
    ]
    res = scorer.score_graph(rnd, replies, set(), {"n-start", "n-end-good"}, end_node)
    assert "c-pool" in hits(res)
    # Sem juntar entre falas caso um padrão limite a frase (e c-action só olha a-plan)
    assert "c-action" not in hits(res)


def test_graph_penalty_by_visited_node():
    rnd = graph_round()
    end_bad = next(n for n in rnd.nodes if n.id == "n-maxconn")
    res = scorer.score_graph(rnd, [], set(), {"n-start", "n-maxconn"}, end_bad)
    assert "p-maxconn" in hits(res)
    pen = next(c for c in res.criteria if c.id == "p-maxconn")
    assert pen.earned == -3
    assert res.score == 0  # piso em zero


def test_graph_result_uses_end_node_outcome():
    rnd = graph_round()
    end_good = next(n for n in rnd.nodes if n.id == "n-end-good")
    res = scorer.score_graph(
        rnd,
        [("a-status", "O pool está esgotado"), ("a-plan", "Vamos reverter a feature")],
        {"g-stack"},
        {"n-start", "n-call", "n-end-good"},
        end_good,
    )
    assert res.ending == "good"
    assert end_good.outcome is not None
    assert res.explanation == end_good.outcome.explanation
    assert res.next_narrative == end_good.outcome.next_narrative
    assert res.score == 8 and res.grade == Grade.S


def test_pending_probes_order_cap_and_probe_action_id():
    rnd = graph_round()
    third = rnd.rubric[0].model_copy(
        update={"id": "c-extra", "probe": "Terceira pergunta?", "match": [["xyz"]]}
    )
    rnd_three = rnd.model_copy(update={"rubric": [*rnd.rubric, third]})

    pending = scorer.pending_probes(rnd_three, [], [])
    assert [c.id for c in pending] == ["c-pool", "c-action"]

    pending_after_pool = scorer.pending_probes(
        rnd_three, [("a-status", "O pool está esgotado")], []
    )
    assert [c.id for c in pending_after_pool] == ["c-action", "c-extra"]

    end_good = next(n for n in rnd.nodes if n.id == "n-end-good")
    res = scorer.score_graph(
        rnd,
        [("probe:c-action", "Vamos reverter a feature.")],
        set(),
        {"n-start", "n-end-good"},
        end_good,
    )
    assert "c-action" in hits(res)
