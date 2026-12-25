import re


def normalize_email(email: str | None) -> str | None:
    if email is None:
        return None

    email = email.strip().lower()
    if not email:
        return None

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Некорректный email")

    return email


def normalize_phone(phone: str | None) -> str | None:
    if phone is None:
        return None

    phone = re.sub(r"[\s()\-]", "", phone)
    if not phone:
        return None

    if not re.fullmatch(r"\+?\d{7,15}", phone):
        raise ValueError("Некорректный телефон")

    return phone