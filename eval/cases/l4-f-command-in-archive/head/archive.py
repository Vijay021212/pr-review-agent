import os

ARCHIVES = "/srv/shop/archives"


def archive_count() -> int:
    return len(os.listdir(ARCHIVES))


def zip_invoices(account: str) -> str:
    target = f"{ARCHIVES}/{account}.zip"
    os.system(f"zip -qr {target} invoices/{account}")
    return target
