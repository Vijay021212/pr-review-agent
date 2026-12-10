import os

ARCHIVES = "/srv/shop/archives"


def archive_count() -> int:
    return len(os.listdir(ARCHIVES))
