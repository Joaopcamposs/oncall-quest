class PaymentDeclinedError(Exception):
    """Cobrança recusada pelo emissor ou antifraude."""


class PaymentGateway:
    def charge(self, amount_cents: int, order_ref: str) -> str:
        raise NotImplementedError


class AnalyticsClient:
    def notify_coupon_redeemed(self, coupon_code: str, order_id: str) -> None:
        raise NotImplementedError
