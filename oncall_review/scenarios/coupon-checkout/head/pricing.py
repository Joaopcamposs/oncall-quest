from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CheckoutTotals:
    subtotal_cents: int
    discount_cents: int
    total_cents: int


def calculate_totals(subtotal_cents: int, discount_percent: int) -> CheckoutTotals:
    if subtotal_cents < 0:
        raise ValueError("Subtotal não pode ser negativo.")
    if discount_percent < 0 or discount_percent > 100:
        raise ValueError("Percentual de desconto deve estar entre 0 e 100.")
    if discount_percent == 0:
        return CheckoutTotals(
            subtotal_cents=subtotal_cents,
            discount_cents=0,
            total_cents=subtotal_cents,
        )

    subtotal_reais = subtotal_cents / 100
    discount_reais = round(subtotal_reais * (discount_percent / 100), 2)
    final_reais = subtotal_reais - discount_reais
    discount_cents = int(discount_reais * 100)
    total_cents = int(final_reais * 100)
    return CheckoutTotals(
        subtotal_cents=subtotal_cents,
        discount_cents=discount_cents,
        total_cents=total_cents,
    )
