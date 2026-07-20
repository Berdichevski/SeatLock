import asyncio
import logging

from prometheus_client import start_http_server

from app.core.config import settings
from app.core.logging import configure_logging
from app.db.session import SessionFactory, engine
from app.workers.email_outbox import process_email_outbox
from app.workers.expired_reservations import release_expired_reservations
from app.workers.scheduled_events import update_scheduled_events

logger = logging.getLogger("seatlock.worker")


async def run() -> None:
    configure_logging()
    start_http_server(settings.worker_metrics_port)
    logger.info("worker_started metrics_port=%s", settings.worker_metrics_port)
    try:
        while True:
            try:
                async with SessionFactory() as session:
                    released = await release_expired_reservations(
                        session, batch_size=settings.worker_batch_size
                    )
                async with SessionFactory() as session:
                    transitioned = await update_scheduled_events(session)
                delivered = await process_email_outbox(SessionFactory)
                if released or transitioned or delivered:
                    logger.info(
                        "worker_cycle released=%s transitioned=%s emails=%s",
                        released,
                        transitioned,
                        delivered,
                    )
            except Exception:
                logger.exception("worker_cycle_failed")
            await asyncio.sleep(settings.worker_interval_seconds)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
