class PaymentDeclinedError(Exception):
    """Cobrança recusada pelo emissor ou antifraude."""


class PaymentGateway:
    """Cliente HTTP do gateway de pagamentos (timeout padrão de 5 s)."""

    def charge(self, amount_cents: int, order_ref: str) -> str:
        """Executa cobrança em centavos inteiros.

        Latência típica em produção: 200 ms a 3 s. Chamadas repetidas com o
        mesmo `order_ref` são idempotentes no gateway e cobradas uma única vez,
        devolvendo a referência original. Quando `amount_cents == 0`, devolve
        uma confirmação interna imediata sem acionar cartão.
        """
        raise NotImplementedError

    def fetch_status(self, order_ref: str) -> str:
        """Consulta o status atual de uma cobrança pelo `order_ref`."""
        raise NotImplementedError

    def refund(self, payment_ref: str, reason: str) -> str:
        """Solicita estorno total de uma cobrança previamente confirmada."""
        raise NotImplementedError


class AnalyticsClient:
    """Publica eventos de negócio para campanhas de CRM e métricas."""

    def notify_coupon_redeemed(self, coupon_code: str, order_id: str) -> None:
        """Dispara evento externo de resgate de cupom (aciona e-mail de CRM)."""
        raise NotImplementedError

    def track_checkout_step(self, step: str, customer_id: int) -> None:
        """Registra etapa do funil de checkout para acompanhamento."""
        raise NotImplementedError
