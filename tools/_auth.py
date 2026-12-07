"""API token for local tools: SALEFOX_API_TOKEN env, else ~/.sale-fox/api_token (created by the app)."""
import os
from pathlib import Path


def token_headers() -> dict:
    token = os.environ.get("SALEFOX_API_TOKEN", "").strip()
    if not token:
        path = Path(os.environ.get("SALEFOX_TOKEN_FILE", str(Path.home() / ".sale-fox" / "api_token")))
        token = path.read_text(encoding="utf-8").strip() if path.exists() else ""
    return {"Content-Type": "application/json", "X-SaleFox-Token": token}
