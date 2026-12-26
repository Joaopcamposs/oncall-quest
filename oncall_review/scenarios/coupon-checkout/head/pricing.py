from dataclasses import dataclass

MIN_ORDER_SUBTOTAL_CENTS = 1000
MAX_ORDER_SUBTOTAL_CENTS = 50000


@dataclass(frozen=True, slots=True)
class CheckoutTotals:
    subtotal_cents: int
    discount_cents: int
    total_cents: int
    discount_percent: int


def validate_subtotal(subtotal_cents: int) -> None:
    if subtotal_cents < MIN_ORDER_SUBTOTAL_CENTS:
        raise ValueError("Subtotal abaixo do valor mínimo permitido para checkout.")
    if subtotal_cents > MAX_ORDER_SUBTOTAL_CENTS:
        raise ValueError("Subtotal excede o limite permitido para checkout.")


def format_cents_brl(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    absolute = abs(cents)
    reais = absolute // 100
    fraction = absolute % 100
    return f"{sign}R$ {reais},{fraction:02d}"


def calculate_totals(subtotal_cents: int, discount_percent: int) -> CheckoutTotals:
    validate_subtotal(subtotal_cents)
    if discount_percent < 0 or discount_percent > 100:
        raise ValueError("Percentual de desconto deve estar entre 0 e 100.")
    if discount_percent == 0:
        return CheckoutTotals(
            subtotal_cents=subtotal_cents,
            discount_cents=0,
            total_cents=subtotal_cents,
            discount_percent=0,
        )

    discount_cents = (subtotal_cents * discount_percent) // 100
    total_cents = subtotal_cents - discount_cents
    return CheckoutTotals(
        subtotal_cents=subtotal_cents,
        discount_cents=discount_cents,
        total_cents=total_cents,
        discount_percent=discount_percent,
    )


def describe_totals(totals: CheckoutTotals) -> dict[str, str]:
    return {
        "subtotal": format_cents_brl(totals.subtotal_cents),
        "discount": format_cents_brl(totals.discount_cents),
        "total": format_cents_brl(totals.total_cents),
    }
