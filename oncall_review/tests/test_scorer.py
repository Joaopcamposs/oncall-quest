"""Testes da tabela inteira de pontuação e de estratégias de burla."""

from pathlib import Path

import pytest

from oncall_review.backend.domain.categories import CategoryId
from oncall_review.backend.domain.scenario import Grade, Scenario, Verdict
from oncall_review.backend.schemas import ReviewCommentInput
from oncall_review.backend.services.scenario_loader import ScenarioLoader
from oncall_review.backend.services.scorer import ReviewScorer


def _load_scenarios() -> list[Scenario]:
    return ScenarioLoader(Path("oncall_review/scenarios")).load_all()


@pytest.fixture(scope="module")
def scenarios() -> dict[str, Scenario]:
    return {item.id: item for item in _load_scenarios()}


def test_scoring_table_covers_every_rule(scenarios):
    scorer = ReviewScorer()
    easy = scenarios["customer-order-history"]
    issues = {item.id: item for item in easy.answer_key.issues}

    idor_ref_1 = issues["idor-order-detail"].accepted_lines[0]
    idor_ref_2 = issues["idor-order-detail"].accepted_lines[2]
    n1_ref = issues["n-plus-one-order-items"].accepted_lines[1]
    limit_ref = issues["unbounded-limit"].accepted_lines[0]
    suspicious_ref = easy.answer_key.suspicious_correct[0].line
    minor_ref = easy.answer_key.minor_notes[0].lines[0]

    # Acerto cheio + duplicata aceita (0) + observação menor (0) + falso positivo (-10).
    result = scorer.score(
        easy,
        Verdict.REQUEST_CHANGES,
        [
            ReviewCommentInput(
                file=idor_ref_1.file,
                side=idor_ref_1.side,
                line=idor_ref_1.line,
                category=CategoryId.AUTH_AND_LEAK,
            ),
            ReviewCommentInput(
                file=idor_ref_2.file,
                side=idor_ref_2.side,
                line=idor_ref_2.line,
                category=CategoryId.AUTH_AND_LEAK,
            ),
            ReviewCommentInput(
                file=n1_ref.file,
                side=n1_ref.side,
                line=n1_ref.line,
                category=CategoryId.RESOURCES_LIMITS,  # errada -> metade (15)
            ),
            ReviewCommentInput(
                file=limit_ref.file,
                side=limit_ref.side,
                line=limit_ref.line,
                category=CategoryId.RESOURCES_LIMITS,
            ),
            ReviewCommentInput(
                file=minor_ref.file,
                side=minor_ref.side,
                line=minor_ref.line,
                category=CategoryId.QUERY_PERFORMANCE,
            ),
            ReviewCommentInput(
                file=suspicious_ref.file,
                side=suspicious_ref.side,
                line=suspicious_ref.line,
                category=CategoryId.BUSINESS_LOGIC,
            ),
        ],
    )
    assert result.breakdown.issues_earned == 40 + 15 + 30
    assert result.breakdown.duplicate_penalties == 0
    assert result.breakdown.false_positive_penalties == -10
    assert result.breakdown.verdict_penalty == 0
    assert result.score == 75
    assert result.grade == Grade.A


def test_line_tolerance_accepts_nearby_only_with_accepted_category(scenarios):
    scorer = ReviewScorer()
    medium = scenarios["coupon-checkout"]
    issues = {item.id: item for item in medium.answer_key.issues}

    # Em pricing.py, a linha `total_cents = subtotal_cents - discount_cents` fica a 1 linha de
    # `discount_cents = ...` (problema `discount-truncates-cents`, peso 18).
    money_issue = issues["discount-truncates-cents"]
    exact_line = money_issue.accepted_lines[0]
    nearby_line = exact_line.line + 1

    # Com categoria aceita a <= 3 linhas: acerto inteiro (18 pts).
    hit_nearby = scorer.score(
        medium,
        Verdict.REQUEST_CHANGES,
        [
            ReviewCommentInput(
                file=exact_line.file,
                side=exact_line.side,
                line=nearby_line,
                category=CategoryId.MONEY_ROUNDING,
            )
        ],
    )
    assert hit_nearby.breakdown.issues_earned == 18
    assert hit_nearby.breakdown.false_positive_penalties == 0

    # Com categoria errada na linha vizinha (não exata): falso positivo (-10), sem metade do peso.
    wrong_nearby = scorer.score(
        medium,
        Verdict.REQUEST_CHANGES,
        [
            ReviewCommentInput(
                file=exact_line.file,
                side=exact_line.side,
                line=nearby_line,
                category=CategoryId.BUSINESS_LOGIC,
            )
        ],
    )
    assert wrong_nearby.breakdown.issues_earned == 0
    assert wrong_nearby.breakdown.false_positive_penalties == -10

    # Com categoria aceita fora da tolerância (> 3 linhas): falso positivo (-10).
    too_far = scorer.score(
        medium,
        Verdict.REQUEST_CHANGES,
        [
            ReviewCommentInput(
                file=exact_line.file,
                side=exact_line.side,
                line=exact_line.line - 5,
                category=CategoryId.MONEY_ROUNDING,
            )
        ],
    )
    assert too_far.breakdown.issues_earned == 0
    assert too_far.breakdown.false_positive_penalties == -10

    # Linha suspeita correta dentro de 3 linhas de um problema NÃO é capturada por tolerância.
    hard = scenarios["payment-webhook-balance"]
    neg_balance_guard = next(
        s for s in hard.answer_key.suspicious_correct if s.id == "negative-balance-allowed"
    )
    suspicious_hit = scorer.score(
        hard,
        Verdict.REQUEST_CHANGES,
        [
            ReviewCommentInput(
                file=neg_balance_guard.line.file,
                side=neg_balance_guard.line.side,
                line=neg_balance_guard.line.line,
                category=CategoryId.DATE_TIMEZONE,
            )
        ],
    )
    assert suspicious_hit.breakdown.issues_earned == 0
    assert suspicious_hit.breakdown.false_positive_penalties == -10


def test_minor_note_within_tolerance_converts_only_with_accepted_category(scenarios):
    scorer = ReviewScorer()
    medium = scenarios["coupon-checkout"]
    # `update-missing-active-expiry` fica 3 linhas acima de `session.execute(stmt)`
    # (problema `coupon-reserve-unchecked-rowcount`, peso 26).
    minor = next(m for m in medium.answer_key.minor_notes if m.id == "update-missing-active-expiry")
    minor_ref = minor.lines[0]

    # Com categoria aceita a <= 3 linhas: converte em acerto inteiro (26 pts).
    converted = scorer.score(
        medium,
        Verdict.REQUEST_CHANGES,
        [
            ReviewCommentInput(
                file=minor_ref.file,
                side=minor_ref.side,
                line=minor_ref.line,
                category=CategoryId.CONCURRENCY,
            )
        ],
    )
    assert converted.breakdown.issues_earned == 26
    assert converted.comments[0].outcome == "hit"

    # Com categoria não aceita pelo problema próximo: segue observação menor (0 pt, sem desconto).
    kept_minor = scorer.score(
        medium,
        Verdict.REQUEST_CHANGES,
        [
            ReviewCommentInput(
                file=minor_ref.file,
                side=minor_ref.side,
                line=minor_ref.line,
                category=CategoryId.AUTH_AND_LEAK,
            )
        ],
    )
    assert kept_minor.breakdown.issues_earned == 0
    assert kept_minor.breakdown.false_positive_penalties == 0
    assert kept_minor.comments[0].outcome == "minor_note"


def test_near_miss_hint_on_false_positive(scenarios):
    scorer = ReviewScorer()
    easy = scenarios["customer-order-history"]
    limit_issue = next(i for i in easy.answer_key.issues if i.id == "unbounded-limit")
    target_ref = limit_issue.primary_line

    # 5 linhas acima no mesmo arquivo, mesma categoria aceita, problema não achado -> dica "Perto:".
    near_fp = scorer.score(
        easy,
        Verdict.REQUEST_CHANGES,
        [
            ReviewCommentInput(
                file=target_ref.file,
                side=target_ref.side,
                line=target_ref.line - 5,
                category=CategoryId.RESOURCES_LIMITS,
            )
        ],
    )
    assert near_fp.breakdown.false_positive_penalties == -10
    assert near_fp.score == 0
    assert f"Perto: o problema está na linha {target_ref.line}." in near_fp.comments[0].explanation

    # Categoria diferente não recebe a dica.
    diff_cat = scorer.score(
        easy,
        Verdict.REQUEST_CHANGES,
        [
            ReviewCommentInput(
                file=target_ref.file,
                side=target_ref.side,
                line=target_ref.line - 5,
                category=CategoryId.STALE_CACHE,
            )
        ],
    )
    assert "Perto:" not in diff_cat.comments[0].explanation

    # Se o problema já foi achado em outra marcação, não exibe a dica "Perto:".
    already_hit = scorer.score(
        easy,
        Verdict.REQUEST_CHANGES,
        [
            ReviewCommentInput(
                file=target_ref.file,
                side=target_ref.side,
                line=target_ref.line,
                category=CategoryId.RESOURCES_LIMITS,
            ),
            ReviewCommentInput(
                file=target_ref.file,
                side=target_ref.side,
                line=target_ref.line - 5,
                category=CategoryId.RESOURCES_LIMITS,
            ),
        ],
    )
    assert already_hit.breakdown.issues_earned == 30
    assert already_hit.breakdown.false_positive_penalties == -10
    assert "Perto:" not in already_hit.comments[1].explanation


def test_exact_line_of_a_with_neighbor_b_category_scores_b_and_is_order_independent(scenarios):
    scorer = ReviewScorer()

    # Coupon 140/141: charge(...) (charge-random-order-ref) e except PaymentDeclinedError
    # (declined-payment-leaks-coupon).
    coupon = scenarios["coupon-checkout"]
    c140 = ReviewCommentInput(
        file="service.py", side="new", line=140, category=CategoryId.ERROR_HANDLING
    )
    c141 = ReviewCommentInput(
        file="service.py", side="new", line=141, category=CategoryId.ERROR_HANDLING
    )
    c135 = ReviewCommentInput(
        file="service.py", side="new", line=135, category=CategoryId.IDEMPOTENCY
    )

    assert scorer.score(coupon, Verdict.REQUEST_CHANGES, [c141]).score == 18
    assert scorer.score(coupon, Verdict.REQUEST_CHANGES, [c140]).score == 18
    assert scorer.score(coupon, Verdict.REQUEST_CHANGES, [c135, c141]).score == 42
    fwd = scorer.score(coupon, Verdict.REQUEST_CHANGES, [c135, c140])
    rev = scorer.score(coupon, Verdict.REQUEST_CHANGES, [c140, c135])
    assert fwd.score == 42
    assert rev.score == 42
    assert fwd.breakdown == rev.breakdown
    assert {i.id: (i.status, i.earned_points) for i in fwd.issues} == {
        i.id: (i.status, i.earned_points) for i in rev.issues
    }

    # Coupon 167/168-169: analytics-before-commit (transaction) e except IntegrityError
    # (declined-payment-leaks-coupon: business_logic, transaction, error_handling).
    c167 = ReviewCommentInput(
        file="service.py", side="new", line=167, category=CategoryId.ERROR_HANDLING
    )
    c167_tx = ReviewCommentInput(
        file="service.py", side="new", line=167, category=CategoryId.TRANSACTION
    )
    c168 = ReviewCommentInput(
        file="service.py", side="new", line=168, category=CategoryId.ERROR_HANDLING
    )
    c169 = ReviewCommentInput(
        file="service.py", side="new", line=169, category=CategoryId.TRANSACTION
    )
    assert scorer.score(coupon, Verdict.REQUEST_CHANGES, [c167]).score == 18
    assert scorer.score(coupon, Verdict.REQUEST_CHANGES, [c168]).score == 18
    assert scorer.score(coupon, Verdict.REQUEST_CHANGES, [c169]).score == 18
    assert scorer.score(coupon, Verdict.REQUEST_CHANGES, [c167, c168]).score == 18
    assert scorer.score(coupon, Verdict.REQUEST_CHANGES, [c167_tx, c168]).score == 32

    # Webhook 100-101: processed_at (ledger-uses-processing-clock: date_timezone, business_logic)
    # e _record_event_delivery (event-committed-before-apply: idempotency, transaction,
    # error_handling).
    webhook = scenarios["payment-webhook-balance"]
    w100_idem = ReviewCommentInput(
        file="webhook_service.py", side="new", line=100, category=CategoryId.IDEMPOTENCY
    )
    w101_date = ReviewCommentInput(
        file="webhook_service.py", side="new", line=101, category=CategoryId.DATE_TIMEZONE
    )
    assert scorer.score(webhook, Verdict.REQUEST_CHANGES, [w100_idem]).score == 20
    assert scorer.score(webhook, Verdict.REQUEST_CHANGES, [w101_date]).score == 14
    wf = scorer.score(webhook, Verdict.REQUEST_CHANGES, [w100_idem, w101_date])
    wr = scorer.score(webhook, Verdict.REQUEST_CHANGES, [w101_date, w100_idem])
    assert wf.score == 34 and wr.score == 34
    assert wf.breakdown == wr.breakdown

    # Order-history 33-36: linha 33 (minor_note before_created_at) converte com categoria aceita
    # de limit (linha 32), enquanto linha 36 (suspicious_correct) nunca converte.
    easy = scenarios["customer-order-history"]
    o33_res = ReviewCommentInput(
        file="router.py", side="new", line=33, category=CategoryId.RESOURCES_LIMITS
    )
    o33_date = ReviewCommentInput(
        file="router.py", side="new", line=33, category=CategoryId.DATE_TIMEZONE
    )
    o36_res = ReviewCommentInput(
        file="router.py", side="new", line=36, category=CategoryId.RESOURCES_LIMITS
    )
    assert scorer.score(easy, Verdict.REQUEST_CHANGES, [o33_res]).score == 30
    o33_minor = scorer.score(easy, Verdict.REQUEST_CHANGES, [o33_date])
    assert o33_minor.score == 0 and o33_minor.comments[0].outcome == "minor_note"
    o36_fp = scorer.score(easy, Verdict.REQUEST_CHANGES, [o36_res])
    assert o36_fp.breakdown.false_positive_penalties == -10
    assert o36_fp.comments[0].outcome == "false_positive"

    # Somar uma marcação certa nunca baixa a nota de outra já certa.
    only_140 = scorer.score(coupon, Verdict.REQUEST_CHANGES, [c140]).score
    with_135 = scorer.score(coupon, Verdict.REQUEST_CHANGES, [c140, c135]).score
    assert with_135 >= only_140
    # Se nenhuma vizinha aceitar, ainda vale metade do problema da própria linha (24 -> 12).
    c140_weird = ReviewCommentInput(
        file="service.py", side="new", line=140, category=CategoryId.STALE_CACHE
    )
    weird_res = scorer.score(coupon, Verdict.REQUEST_CHANGES, [c140_weird])
    assert weird_res.score == 12
    assert weird_res.comments[0].outcome == "wrong_category"
    assert weird_res.comments[0].issue_id == "charge-random-order-ref"


def test_scoring_table_duplicates_verdict_and_floor(scenarios):
    scorer = ReviewScorer()
    easy = scenarios["customer-order-history"]
    issues = {item.id: item for item in easy.answer_key.issues}

    idor_ref_1 = issues["idor-order-detail"].accepted_lines[0]
    idor_ref_2 = issues["idor-order-detail"].accepted_lines[2]
    n1_ref = issues["n-plus-one-order-items"].accepted_lines[1]
    limit_ref = issues["unbounded-limit"].accepted_lines[0]
    suspicious_ref = easy.answer_key.suspicious_correct[0].line

    # Duplicata errada depois de outra marcação já ter acertado: desconta 10 (mesmo fora de ordem).
    dup_wrong = scorer.score(
        easy,
        Verdict.REQUEST_CHANGES,
        [
            ReviewCommentInput(
                file=idor_ref_2.file,
                side=idor_ref_2.side,
                line=idor_ref_2.line,
                category=CategoryId.BUSINESS_LOGIC,
            ),
            ReviewCommentInput(
                file=idor_ref_1.file,
                side=idor_ref_1.side,
                line=idor_ref_1.line,
                category=CategoryId.AUTH_AND_LEAK,
            ),
            ReviewCommentInput(
                file=n1_ref.file,
                side=n1_ref.side,
                line=n1_ref.line,
                category=CategoryId.QUERY_PERFORMANCE,
            ),
            ReviewCommentInput(
                file=limit_ref.file,
                side=limit_ref.side,
                line=limit_ref.line,
                category=CategoryId.RESOURCES_LIMITS,
            ),
        ],
    )
    assert dup_wrong.breakdown.duplicate_penalties == -10
    assert dup_wrong.score == 90
    assert dup_wrong.grade == Grade.S

    # Aprovar PR com problema grave: desconta 20.
    approved = scorer.score(
        easy,
        Verdict.APPROVE,
        [
            ReviewCommentInput(
                file=idor_ref_1.file,
                side=idor_ref_1.side,
                line=idor_ref_1.line,
                category=CategoryId.AUTH_AND_LEAK,
            ),
            ReviewCommentInput(
                file=n1_ref.file,
                side=n1_ref.side,
                line=n1_ref.line,
                category=CategoryId.QUERY_PERFORMANCE,
            ),
            ReviewCommentInput(
                file=limit_ref.file,
                side=limit_ref.side,
                line=limit_ref.line,
                category=CategoryId.RESOURCES_LIMITS,
            ),
        ],
    )
    assert approved.breakdown.approved_with_severe is True
    assert approved.breakdown.verdict_penalty == -20
    assert approved.score == 80
    assert approved.grade == Grade.A

    # Piso em zero mesmo com vários falsos positivos.
    fp_comment = ReviewCommentInput(
        file=suspicious_ref.file,
        side=suspicious_ref.side,
        line=suspicious_ref.line,
        category=CategoryId.BUSINESS_LOGIC,
    )
    floored = scorer.score(easy, Verdict.APPROVE, [fp_comment])
    assert floored.breakdown.raw_score == -30
    assert floored.score == 0
    assert floored.grade == Grade.C


def test_grade_boundaries():
    scorer = ReviewScorer()
    assert scorer.grade_for(100) == Grade.S
    assert scorer.grade_for(90) == Grade.S
    assert scorer.grade_for(89) == Grade.A
    assert scorer.grade_for(75) == Grade.A
    assert scorer.grade_for(74) == Grade.B
    assert scorer.grade_for(55) == Grade.B
    assert scorer.grade_for(54) == Grade.C
    assert scorer.grade_for(0) == Grade.C


@pytest.mark.parametrize(
    "scenario_id", ["customer-order-history", "coupon-checkout", "payment-webhook-balance"]
)
def test_gaming_strategies_never_exceed_grade_c(scenarios, scenario_id):
    scorer = ReviewScorer()
    scenario = scenarios[scenario_id]

    # Estratégia 1: marcar as primeiras 20 linhas do diff com uma categoria fixa.
    first_20: list[ReviewCommentInput] = []
    for file in scenario.files:
        for hunk in file.hunks:
            for diff_line in hunk.lines:
                ref = diff_line.comment_ref(file.path)
                first_20.append(
                    ReviewCommentInput(
                        file=ref.file,
                        side=ref.side,
                        line=ref.line,
                        category=CategoryId.BUSINESS_LOGIC,
                    )
                )
                if len(first_20) == 20:
                    break
            if len(first_20) == 20:
                break
        if len(first_20) == 20:
            break
    spam_result = scorer.score(scenario, Verdict.REQUEST_CHANGES, first_20)
    assert spam_result.grade == Grade.C

    # Estratégia 2: marcar uma linha por hunk (até 20).
    one_per_hunk: list[ReviewCommentInput] = []
    for file in scenario.files:
        for hunk in file.hunks:
            mid = hunk.lines[len(hunk.lines) // 2]
            ref = mid.comment_ref(file.path)
            one_per_hunk.append(
                ReviewCommentInput(
                    file=ref.file,
                    side=ref.side,
                    line=ref.line,
                    category=CategoryId.CONCURRENCY,
                )
            )
            if len(one_per_hunk) == 20:
                break
    hunk_result = scorer.score(scenario, Verdict.REQUEST_CHANGES, one_per_hunk)
    assert hunk_result.grade == Grade.C

    # Estratégia 3: mesmo acertando todas as linhas reais, repetir a mesma categoria em outros
    # trechos (até completar 20 marcações) nunca passa de C.
    extra_lines: list[ReviewCommentInput] = []
    issue_keys = {issue.primary_line.key() for issue in scenario.answer_key.issues}
    for file in scenario.files:
        for hunk in file.hunks:
            for diff_line in hunk.lines:
                ref = diff_line.comment_ref(file.path)
                if ref.key() not in issue_keys:
                    extra_lines.append(
                        ReviewCommentInput(
                            file=ref.file,
                            side=ref.side,
                            line=ref.line,
                            category=CategoryId.BUSINESS_LOGIC,
                        )
                    )
    for category in CategoryId:
        comments = [
            ReviewCommentInput(
                file=issue.primary_line.file,
                side=issue.primary_line.side,
                line=issue.primary_line.line,
                category=category,
            )
            for issue in scenario.answer_key.issues
        ]
        # Completa com linhas normais do diff usando a mesma categoria repetida.
        for extra in extra_lines[: 20 - len(comments)]:
            comments.append(
                ReviewCommentInput(
                    file=extra.file,
                    side=extra.side,
                    line=extra.line,
                    category=category,
                )
            )
        repeat_result = scorer.score(scenario, Verdict.REQUEST_CHANGES, comments)
        assert repeat_result.grade == Grade.C, (
            f"{scenario_id} com {category} deu {repeat_result.score}"
        )


def test_all_example_reviews_match_declared_scores(scenarios):
    scorer = ReviewScorer()
    for scenario in scenarios.values():
        for example in scenario.answer_key.example_reviews:
            result = scorer.score(
                scenario,
                example.verdict,
                [
                    ReviewCommentInput(
                        file=item.file,
                        side=item.side,
                        line=item.line,
                        category=item.category,
                        note=item.note,
                    )
                    for item in example.comments
                ],
            )
            assert result.score == example.expected_score
            assert result.grade == example.expected_grade
