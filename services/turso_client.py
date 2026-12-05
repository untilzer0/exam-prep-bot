"""Клиент Turso (libSQL) по HTTP API (Hrana pipeline) — без нативных зависимостей."""
import base64

import httpx


def _hrana_value(v):
    """Преобразовать значение Python в типизированное значение Hrana."""
    if v is None:
        return {"type": "null"}
    if isinstance(v, bool):
        return {"type": "integer", "value": "1" if v else "0"}
    if isinstance(v, int):
        return {"type": "integer", "value": str(v)}
    if isinstance(v, float):
        return {"type": "float", "value": v}
    return {"type": "text", "value": str(v)}


def _unhrana(v):
    """Преобразовать типизированное значение Hrana в значение Python."""
    if not isinstance(v, dict):
        return v
    t = v.get("type")
    val = v.get("value")
    if t == "null":
        return None
    if t == "integer":
        return int(val) if val is not None else None
    if t == "float":
        return float(val) if val is not None else None
    if t == "blob":
        return base64.b64decode(val) if val else None
    return val  # text


class TursoClient:
    def __init__(self, url: str, token: str):
        host = url.replace("libsql://", "https://").replace("http://", "https://").rstrip("/")
        self.url = host + "/v2/pipeline"
        self.token = token

    async def execute(self, sql: str, params=()):
        """Выполнить один SQL-запрос. Вернуть (cols, rows)."""
        args = [_hrana_value(p) for p in params]
        payload = {
            "requests": [
                {"type": "execute", "stmt": {"sql": sql, "args": args}},
                {"type": "close"},
            ]
        }
        headers = {"Authorization": f"Bearer {self.token}"}
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(self.url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()

        result = data.get("results", [{}])[0]
        if result.get("type") == "error":
            msg = result.get("error", {}).get("message", "turso error")
            raise RuntimeError(msg)

        r = result.get("response", {}).get("result", {})
        cols = [c.get("name") for c in r.get("cols", [])]
        rows = [[_unhrana(cell) for cell in row] for row in r.get("rows", [])]
        return cols, rows
