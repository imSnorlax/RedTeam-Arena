import os
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session

from app.api.auth import throttle
from app.core.config import database_url, signing_key
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models import Role


@pytest.fixture(scope="session")
def storage(tmp_path_factory):
    if os.getenv("ARENA_TEST_POSTGRES") == "1":
        from alembic import command
        from alembic.config import Config

        admin_url = database_url()
        admin = create_engine(admin_url)
        schema = "test_arena_" + uuid4().hex
        with admin.begin() as conn:
            conn.execute(text(f"CREATE SCHEMA {schema}"))
            conn.execute(text(f"GRANT USAGE ON SCHEMA {schema} TO arena_api"))
        test_url = admin_url.update_query_dict({"options": f"-csearch_path={schema}"})
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        try:
            with pytest.MonkeyPatch.context() as patch:
                patch.setenv("DATABASE_URL", test_url.render_as_string(hide_password=False))
                command.upgrade(config, "head")
                command.check(config)
                command.downgrade(config, "base")
                command.upgrade(config, "head")
            engine = create_engine(test_url.update_query_dict({"options": f"-csearch_path={schema} -crole=arena_api"}))
            try:
                yield engine
            finally:
                engine.dispose()
        finally:
            with admin.begin() as conn:
                conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
            admin.dispose()
    else:
        engine = create_engine("sqlite:///" + str(tmp_path_factory.mktemp("db") / "test.sqlite"))
        @event.listens_for(engine, "connect")
        def foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            session.add_all(Role(name=name) for name in ("owner", "analyst", "viewer"))
            session.commit()
        yield engine
        engine.dispose()


@pytest.fixture
def client(storage, monkeypatch):
    monkeypatch.setenv("JWT_SECRET", secrets.token_hex(32))
    signing_key.cache_clear()
    throttle.buckets.clear()
    def test_db():
        with Session(storage, expire_on_commit=False) as session:
            yield session
    app.dependency_overrides[get_db] = test_db
    # The lifespan performs an engine initialization even when each API request
    # uses the dependency override. Point that initialization at the same test
    # database so local SQLite tests never require a configured PostgreSQL driver.
    monkeypatch.setattr("app.main.engine", lambda: storage)
    # Use the real ASGI routes; the storage fixture owns engine lifecycle.
    client = TestClient(app)
    yield client
    client.close()
    app.dependency_overrides.clear()
    signing_key.cache_clear()


@pytest.fixture
def account(client):
    def create():
        body = {"email": f"u{uuid4().hex}@example.org", "password": secrets.token_urlsafe(20)}
        registered = client.post("/api/v1/auth/register", json=body)
        assert registered.status_code == 201, registered.text
        logged = client.post("/api/v1/auth/login", json=body)
        assert logged.status_code == 200, logged.text
        user = registered.json()
        return (user, {"Authorization": "Bearer " + logged.json()["access_token"]}, body)
    return create


@pytest.fixture
def target_body():
    now = datetime.now(UTC)
    return {
        "name": "Student portal", "base_url": "HTTPS://Portal.Example.ORG:443/",
        "description": "Scoped coursework", "environment": "training",
        "authorized_scope": {"authorization_ref": "Course approval 17",
                             "valid_from": (now - timedelta(hours=1)).isoformat(),
                             "valid_until": (now + timedelta(days=1)).isoformat(),
                             "endpoints": [{"method": "GET", "path": "/catalog"}]},
    }
