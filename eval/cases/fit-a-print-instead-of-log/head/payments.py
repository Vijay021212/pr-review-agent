import logging

log = logging.getLogger(__name__)


def refund(payment: dict) -> dict:
    log.info("refunded payment %s", payment["id"])
    return {**payment, "status": "refunded"}
