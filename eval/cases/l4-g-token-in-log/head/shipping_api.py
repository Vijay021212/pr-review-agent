import json
import logging
import os
import urllib.request

log = logging.getLogger(__name__)
TOKEN = os.environ["SHIPPING_TOKEN"]
BASE_URL = "https://api.shipping.example/v2"


def create_label(order_id: int, address: dict) -> dict:
    url = f"{BASE_URL}/labels"
    headers = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
    body = json.dumps({"order": order_id, "address": address}).encode()
    log.info("POST %s headers=%s", url, headers)
    request = urllib.request.Request(url, body, headers, method="POST")
    with urllib.request.urlopen(request) as response:
        result = json.load(response)
    log.info("label %s created for order %s", result.get("id"), order_id)
    return result
