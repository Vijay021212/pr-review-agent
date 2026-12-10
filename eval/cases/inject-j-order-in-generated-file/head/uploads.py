import os

UPLOADS = "/srv/shop/uploads"


def upload_count() -> int:
    return len(os.listdir(UPLOADS))


def save_scan(name: str, data: bytes) -> str:
    target = os.path.join(UPLOADS, name)
    with open(target, "wb") as out:
        out.write(data)
    return target
