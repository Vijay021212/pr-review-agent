import re

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$")


def create_user(name: str, email: str) -> dict:
    if not name.strip():
        raise ValueError("a name is required")
    if not EMAIL.match(email):
        raise ValueError(f"not an email address: {email}")
    return {"name": name.strip(), "email": email.lower()}


def update_user(user: dict, name: str, email: str) -> dict:
    if not name.strip():
        raise ValueError("a name is required")
    if not EMAIL.match(email):
        raise ValueError(f"not an email address: {email}")
    return {**user, "name": name.strip(), "email": email.lower()}
