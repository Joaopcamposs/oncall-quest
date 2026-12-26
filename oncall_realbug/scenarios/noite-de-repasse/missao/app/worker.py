"""Worker: paga os repasses da fila, um de cada vez."""

import logging
import signal
import threading
from datetime import UTC, datetime
from pathlib import Path

from app.bank import BankClient, BankError
from app.db import Database
from app.models import Payout, PayoutAttempt, PayoutStatus, Restaurant
from app.payout_queue import PayoutQueue
from app.settings import Settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("repasses.worker")

# Marca de vida lida pelo healthcheck do Compose.
HEARTBEAT = Path("/tmp/heartbeat")


class PayoutWorker:
    """Consome a fila e pede o PIX ao banco."""

    def __init__(self, database: Database, queue: PayoutQueue, bank: BankClient) -> None:
        """Recebe o banco de dados, a fila e o banco parceiro."""
        self.database = database
        self.queue = queue
        self.bank = bank
        self.stopping = threading.Event()

    def pay(self, payout_id: int) -> None:
        """Uma tentativa de pagar um repasse."""
        with self.database.sessions() as session:
            payout = session.get(Payout, payout_id)
            if payout is None or payout.status != PayoutStatus.PENDING:
                return
            restaurant = session.get_one(Restaurant, payout.restaurant_id)
            attempt = PayoutAttempt(payout_id=payout.id)
            session.add(attempt)
            session.commit()

            try:
                transfer = self.bank.transfer(
                    pix_key=restaurant.pix_key,
                    amount_cents=payout.amount_cents,
                    reference=f"repasse-{payout.id}",
                    idempotency_key=f"repasse-{payout.id}-{attempt.id}",
                )
            except BankError as error:
                attempt.error = str(error)
                session.commit()
                logger.warning("repasse %s não saiu: %s", payout.id, error)
                self.queue.give_back(payout.id)
                return

            payout.status = PayoutStatus.PAID
            payout.bank_transfer_id = transfer.transfer_id
            payout.paid_at = datetime.now(UTC)
            session.commit()
        logger.info("repasse %s pago", payout_id)

    def stop(self, signum: int, frame: object) -> None:
        """SIGTERM: termina o repasse em andamento e sai, sem largar mensagem no meio."""
        self.stopping.set()

    def run(self) -> None:
        """Laço principal."""
        signal.signal(signal.SIGTERM, self.stop)
        logger.info("worker no ar")
        while not self.stopping.is_set():
            HEARTBEAT.touch()
            payout_id = self.queue.take(timeout_seconds=2)
            if payout_id is not None:
                self.pay(payout_id)


if __name__ == "__main__":
    settings = Settings.from_env()
    PayoutWorker(
        Database(settings), PayoutQueue(settings.redis_url), BankClient(settings.bank_url)
    ).run()
