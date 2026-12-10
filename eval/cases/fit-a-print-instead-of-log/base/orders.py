import logging

log = logging.getLogger(__name__)


def cancel(order: dict) -> dict:
    log.info("cancelled order %s", order["id"])
    return {**order, "status": "cancelled"}
