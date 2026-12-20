import pytest

from shop import create_app
from shop.db import db, digest


@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "DATABASE": str(tmp_path / "shop.sqlite")})


@pytest.fixture
def client(app):
    return app.test_client()


def write(client, method, url, payload=None, **kwargs):
    return client.open(url, method=method, json=payload or {}, headers={"X-VulnArena-Request": "shop"}, **kwargs)


def register(client, name="Ada", email="ada@example.test"):
    result = write(client, "POST", "/api/register", {"email":email,"name":name,"password":"personal lab password"})
    assert result.status_code == 201, result.data
    return result.json["recovery_code"]


def login(client, email="ada@example.test", password="personal lab password"):
    result = write(client, "POST", "/api/login", {"email":email,"password":password})
    assert result.status_code == 200, result.data
    return result


@pytest.fixture
def shopper(client):
    register(client)
    login(client)
    return client


@pytest.fixture
def integration(app):
    with app.app_context():
        db().execute("UPDATE state SET integration_hash=?", (digest("local-test-token"),))
    return {"Authorization":"Bearer local-test-token"}
