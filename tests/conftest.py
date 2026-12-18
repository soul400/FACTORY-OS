"""Test-only environment. No fall back to DATABASE_URL, and no production workspace."""
import os
import tempfile
from pathlib import Path
import pytest
import secrets

os.environ["APP_ENV"] = "test"
os.environ["OPENAI_COMPAT_ENABLED"] = "false"
_WORKSPACE = tempfile.TemporaryDirectory(prefix="factory-os-test-")
os.environ["WORKSPACE_ROOT"] = _WORKSPACE.name

# Validate before importing any module with a database engine.
if os.environ.get("TEST_DATABASE_URL"):
    from infrastructure.database.test_guard import validated_test_database_url
    validated_test_database_url()


@pytest.fixture(scope="session")
def migrated_test_database():
    from infrastructure.database.test_guard import validated_test_database_url
    if not os.environ.get("TEST_DATABASE_URL"):
        pytest.skip("TEST_DATABASE_URL not provided (integration test not run)")
    validated_test_database_url()
    from alembic import command
    from alembic.config import Config
    from infrastructure.database.session import engine
    from sqlalchemy import text
    from infrastructure.database.test_guard import assert_test_connection
    with engine.connect() as connection:
        assert_test_connection(connection)
    command.upgrade(Config(str(Path(__file__).parents[1] / "alembic.ini")), "head")
    yield engine


@pytest.fixture(autouse=True)
def isolate_integration(request, tmp_path, monkeypatch):
    if "integration" not in request.node.path.parts:
        yield
        return
    from sqlalchemy import text
    from infrastructure.database.session import Base
    from core.config import get_settings
    engine = request.getfixturevalue("migrated_test_database")
    monkeypatch.setattr(get_settings(), "workspace_root", tmp_path / "workspace")
    def truncate():
        with engine.begin() as connection:
            tables = ", ".join('"' + name.replace('"', '""') + '"' for name in Base.metadata.tables)
            connection.execute(text("TRUNCATE " + tables + " RESTART IDENTITY CASCADE"))
    truncate()
    # Authenticate via the real bootstrap/login API for legacy integration tests.
    client = getattr(request.module, "client", None)
    if client is not None:
        secret = secrets.token_urlsafe(32)
        monkeypatch.setattr(get_settings(), "bootstrap_secret", secret)
        assert client.post("/api/v1/auth/bootstrap", json={"username": "test-operator",
            "password": "test-password-only", "bootstrap_secret": secret}).status_code == 201
        assert client.post("/api/v1/auth/login", json={"username": "test-operator",
            "password": "test-password-only"}).status_code == 200
    # Only the model adapter is substituted by default; DB/API/worker are real.
    if os.getenv("FACTORY_TEST_REAL_OLLAMA") != "1":
        from core.models.gateway import OllamaAdapter, ModelInfo, ModelResponse
        monkeypatch.setattr(OllamaAdapter, "discover_models",
                            lambda self: [ModelInfo("qwen2.5:3b", "ollama")])
        monkeypatch.setattr(OllamaAdapter, "chat",
                            lambda self, **kwargs: ModelResponse(
                                "Deterministic test response", kwargs["model"], "ollama", 12, 4, 1))
    yield
    truncate()
