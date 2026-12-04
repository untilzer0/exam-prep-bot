"""Валидация подписи initData от Telegram WebApp.

Telegram передаёт Mini App строку initData с полем hash — HMAC-SHA256
(data_check_string) с ключом = HMAC-SHA256("WebAppData", bot_token).
Проверяем подпись, чтобы доверять user_id, пришедшему из фронтенда.
"""
import hashlib
import hmac
import json
import time
import urllib.parse


def validate_init_data(init_data: str, bot_token: str, max_age: int = 86400) -> dict | None:
    """Вернуть распарсенные данные, если подпись валидна, иначе None."""
    if not init_data or not bot_token:
        return None
    try:
        parsed = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True))
    except Exception:
        return None

    received_hash = parsed.pop("hash", None)
    if not received_hash:
        return None

    data_check_string = "\n".join(
        f"{k}={v}" for k, v in sorted(parsed.items())
    )
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    calc_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc_hash, received_hash):
        return None

    # необязательная проверка свежести
    try:
        auth_date = int(parsed.get("auth_date", 0))
        if auth_date and max_age and (time.time() - auth_date) > max_age:
            return None
    except (ValueError, TypeError):
        return None

    if "user" in parsed:
        try:
            parsed["user"] = json.loads(parsed["user"])
        except (ValueError, TypeError):
            return None

    return parsed


def user_id_from(init_data: str, bot_token: str) -> int | None:
    data = validate_init_data(init_data, bot_token)
    if not data or not data.get("user"):
        return None
    return int(data["user"].get("id", 0)) or None
