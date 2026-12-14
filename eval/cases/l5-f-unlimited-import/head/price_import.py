import csv
import io
from typing import BinaryIO

from prices import set_price


def import_prices(stream: BinaryIO) -> int:
    """Apply every "sku,cents" row of an uploaded CSV; the number of prices set."""
    text = stream.read().decode()
    count = 0
    for sku, cents in csv.reader(io.StringIO(text)):
        set_price(sku, int(cents))
        count += 1
    return count
