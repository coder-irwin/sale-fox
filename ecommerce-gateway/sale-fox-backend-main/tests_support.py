"""Imported by tests: a fixed test token and a Flask test client that sends it (tests never touch ~/.sale-fox)."""
import os

os.environ.setdefault("SALEFOX_API_TOKEN", "test-token-for-unit-tests")
os.environ.setdefault("SALEFOX_RATE_LIMIT", "0")
os.environ.setdefault("PORT", "5077")
import tempfile  # noqa: E402
os.environ.setdefault("SALEFOX_STORE_ANSWERS", os.path.join(tempfile.mkdtemp(prefix="salefox_answers_"), "answers.json"))

from flask.testing import FlaskClient  # noqa: E402


class AuthedClient(FlaskClient):
    def open(self, *args, **kwargs):
        headers = dict(kwargs.pop("headers", None) or {})
        headers.setdefault("X-SaleFox-Token", os.environ["SALEFOX_API_TOKEN"])
        kwargs["headers"] = headers
        kwargs.setdefault("base_url", "http://127.0.0.1:5077")
        return super().open(*args, **kwargs)


def use_authed_client(app):
    app.test_client_class = AuthedClient
    return app


def reset_order_store(csv_path) -> None:
    """Remove a test's order CSV AND the SQLite file derived from it (db.db_path), so each test starts empty."""
    from pathlib import Path
    import db
    csv_path = Path(csv_path)
    csv_path.unlink(missing_ok=True)
    base = csv_path.with_suffix(".sqlite3")
    for suffix in ("", "-wal", "-shm"):
        Path(str(base) + suffix).unlink(missing_ok=True)
    db._initialised.discard(str(base))
