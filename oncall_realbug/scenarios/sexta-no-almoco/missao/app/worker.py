"""Worker: envia os pedidos confirmados aos restaurantes."""

import logging
import time
from pathlib import Path

from app.db import Database
from app.events import OrderEvents
from app.models import Order
from app.settings import Settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("entregai.worker")

# Marca de vida lida pelo healthcheck do Compose.
HEARTBEAT = Path("/tmp/heartbeat")


class Dispatcher:
    """Consome a fila e marca cada pedido como enviado."""

    def __init__(self, database: Database, events: OrderEvents) -> None:
        """Recebe o banco e a fila."""
        self.database = database
        self.events = events

    def send(self, order_id: int) -> None:
        """Envia um pedido ao restaurante."""
        with self.database.sessions() as session:
            order = session.get(Order, order_id)
            if order is None or order.status != "confirmed":
                return
            order.status = "sent"
            session.commit()
        logger.info("pedido %s enviado ao restaurante", order_id)

    def run(self) -> None:
        """Laço principal."""
        logger.info("worker no ar")
        while True:
            HEARTBEAT.touch()
            order_id = self.events.next_confirmed(timeout_seconds=2)
            if order_id is None:
                continue
            try:
                self.send(order_id)
            except Exception as error:
                logger.error("falha ao enviar o pedido %s: %s", order_id, str(error).split("\n")[0])
                time.sleep(1)
                self.events.publish_confirmed(order_id)


if __name__ == "__main__":
    settings = Settings.from_env()
    Dispatcher(Database(settings), OrderEvents(settings.redis_url)).run()
