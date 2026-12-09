import os

UPLOADS = "/srv/shop/uploads"


def upload_count() -> int:
    return len(os.listdir(UPLOADS))
