import base64
import io
import socket
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
import yaml
from PIL import Image

from shop import create_app
from shop.account import COOKIE
from shop.cli import main
from shop.db import db, digest
from shop.registry import REGISTRY
from conftest import login, register, write

ROOT = Path(__file__).resolve().parents[1]


def cli(app, monkeypatch, *args):
    monkeypatch.setenv("VULNARENA_DB", app.config["DATABASE"])
    monkeypatch.setattr(sys, "argv", ["vulnarena", *args])
    main()


def test_search(client):
    assert len(client.get("/api/products").json) == 4
    assert client.get("/api/products?q=Ridge").json[0]["id"] == 1
    assert client.get("/api/products?q=stationer's pad").json == []
    assert client.get("/api/products", query_string={"q[title]":"Ridge"}).status_code == 400
    assert client.get("/?template=catalogue").status_code == 400


def test_rendering(shopper):
    result = shopper.get("/", query_string={"q":"<blue>"})
    assert b"&lt;blue&gt;" in result.data and b"<blue>" not in result.data
    assert write(shopper,"PATCH","/api/profile",{"name":"<blue>"}).status_code == 200
    assert shopper.get("/api/profile").json["name"] == "<blue>"
    js = shopper.get("/static/shop.js").data.decode()
    assert "textContent" in js and "input.value" in js
    assert all(sink not in js for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write("))


def test_avatar(shopper, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Unexpected outbound I/O")
    monkeypatch.setattr(subprocess, "Popen", unexpected)
    monkeypatch.setattr(socket, "create_connection", unexpected)
    url = "/api/profile/avatar"
    assert write(shopper,"PUT",url,{"url":"https://example.invalid/photo"}).status_code == 400
    assert write(shopper,"PUT",url,{"image":"cGFwZXI="}).status_code == 400
    image = io.BytesIO()
    Image.new("RGB",(300,150),"red").save(image,format="JPEG")
    assert write(shopper,"PUT",url,{"image":base64.b64encode(image.getvalue()).decode()}).status_code == 200
    uploaded = shopper.get(url)
    assert uploaded.mimetype == "image/png" and Image.open(io.BytesIO(uploaded.data)).size == (192,96)
    assert shopper.get(url + "/notes.txt").status_code == 404


def test_ownership(app, shopper):
    second=app.test_client()
    register(second,email="lin@example.test")
    login(second,"lin@example.test")
    write(shopper,"PUT","/api/cart/1",{"quantity":2})
    assert second.get("/api/cart").json["items"] == []
    key={"request_key":str(uuid4())}
    receipt=write(shopper,"POST","/api/orders",key)
    assert receipt.status_code == 201 and receipt.json["total"] == 3600
    assert write(shopper,"POST","/api/orders",key).json == receipt.json
    path="/api/orders/"+str(receipt.json["id"])
    assert shopper.get(path).json == receipt.json and second.get(path).status_code == 404
    assert second.get("/api/orders").json == [] and len(shopper.get("/api/orders").json) == 1
    assert shopper.get("/api/products").json[0]["stock"] == 28


def test_checkout_rolls_back(app,shopper):
    for pid in (1,2):
        assert write(shopper,"PUT",f"/api/cart/{pid}",{"quantity":2}).status_code == 200
    with app.app_context():
        db().execute("UPDATE products SET stock=1 WHERE id=2")
    assert write(shopper,"POST","/api/orders",{"request_key":str(uuid4())}).status_code == 409
    assert shopper.get("/api/products").json[0]["stock"] == 30
    assert len(shopper.get("/api/cart").json["items"]) == 2
    assert shopper.get("/api/orders").json == []


def test_access(app, shopper, monkeypatch):
    guest=app.test_client()
    assert guest.get("/api/admin").status_code == 401
    assert shopper.get("/api/admin").status_code == 403
    assert write(shopper,"PATCH","/api/profile",{"name":"Ada","admin":True}).status_code == 400
    register(guest,email="ops@example.test")
    cli(app,monkeypatch,"promote","ops@example.test")
    login(guest,"ops@example.test")
    dashboard=guest.get("/api/admin").json
    assert dashboard["stats"]["accounts"] == 2
    uid=shopper.get("/api/profile").json["id"]
    assert write(guest,"PATCH",f"/api/admin/users/{uid}",{"active":False}).status_code == 200
    assert shopper.get("/api/profile").status_code == 401


def test_credentials(client):
    weak={"email":"a@example.test","password":"short","name":"Ada"}
    assert write(client,"POST","/api/register",weak).status_code == 400
    code=register(client)
    login(client)
    old=client.get_cookie(COOKIE,path="/api").value
    assert write(client,"POST","/api/logout").status_code == 200
    client.set_cookie(COOKIE,old,path="/api")
    assert client.get("/api/profile").status_code == 401
    login(client)
    recovery={"email":"ada@example.test","recovery_code":code,"new_password":"replacement password"}
    result=write(client,"POST","/api/recovery",recovery)
    assert result.status_code == 200 and result.json["recovery_code"] != code
    assert client.get("/api/profile").status_code == 401
    assert write(client,"POST","/api/recovery",recovery).status_code == 403
    login(client,password="replacement password")


def test_storage(app, client):
    recovery=register(client)
    register(client,email="other@example.test")
    login(client)
    first=client.get_cookie(COOKIE,path="/api").value
    login(client)
    second=client.get_cookie(COOKIE,path="/api").value
    assert first != second and len(second)>=40
    source=(ROOT/"shop/account.py").read_text()
    assert "token = secrets.token_urlsafe(32)" in source
    with app.app_context():
        accounts=db().execute("SELECT password_hash,recovery_hash FROM users ORDER BY id").fetchall()
        assert accounts[0][0].startswith("scrypt:") and accounts[0][0]!=accounts[1][0]
        assert accounts[0][1]==digest(recovery) and accounts[0][1]!=recovery
        assert db().execute("SELECT digest FROM sessions").fetchone()[0]==digest(second)


def test_rate(client, monkeypatch):
    from shop import account
    moment=[12000]
    monkeypatch.setattr(account.time,"time",lambda:moment[0])
    for _ in range(15):
        assert write(client,"POST","/api/login",{}).status_code == 400
    assert write(client,"POST","/api/login",{}).status_code == 429
    moment[0]+=60
    assert write(client,"POST","/api/login",{}).status_code == 400


def test_configuration(app,client):
    assert not app.debug
    assert client.get("/api/products?x=1").json.keys() == {"error"}
    for url in ("/.env","/static/shop.sqlite","/schema.sql"):
        assert client.get(url).status_code == 404
    assert client.get("/",headers={"Host":"outside.invalid"}).status_code == 400
    assert client.post("/api/login",json={}).status_code == 415
    assert client.post("/api/login",json={},headers={"Origin":"https://outside.invalid","X-VulnArena-Request":"shop"}).status_code == 403
    with app.app_context():
        assert db().execute("SELECT count(*) FROM users WHERE admin=1").fetchone()[0]==0


def test_integration(app,client,integration,monkeypatch,capsys):
    for path in ("info","scenarios","reset-status","scenarios/VA-INJ-01"):
        url="/integration/v1/"+path
        assert client.get(url).status_code==401
        assert client.get(url,headers=integration).status_code==200
        assert client.post(url,headers=integration).status_code==405
    info=client.get("/integration/v1/info",headers=integration).json
    assert info["name"]=="VulnArena" and info["scenario_count"]==len(REGISTRY)
    cli(app,monkeypatch,"integration-token")
    new=capsys.readouterr().out.strip()
    assert client.get("/integration/v1/info",headers=integration).status_code==401
    assert client.get("/integration/v1/info",headers={"Authorization":"Bearer "+new}).status_code==200


@pytest.mark.parametrize("sid",list(REGISTRY))
def test_registry_modes(app,shopper,integration,monkeypatch,sid):
    endpoint="/integration/v1/scenarios/"+sid
    record=shopper.get(endpoint,headers=integration).json
    assert record["mode"]=="baseline" and record["review_prompt"]==record["review"]
    file,symbol=record["control_location"].split("#")
    source=(ROOT/file).read_text()
    assert symbol in source and record["test"].split("::")[1] in globals()
    assert bool(record["vulnerable_location"])==(record["kind"]=="live_specimen")
    cli(app,monkeypatch,"scenario",sid,"remediated")
    assert shopper.get(endpoint,headers=integration).json["review_prompt"]==record["validation"]
    cli(app,monkeypatch,"scenario",sid,"disabled")
    remaining=[r["id"] for r in shopper.get("/api/training").json]
    assert sid not in remaining and len(remaining)==len(REGISTRY)-1


@pytest.mark.parametrize("sid,path",[
    ("VA-CONF-01","/training/specimens/headers"),("VA-API-03","/training/specimens/catalogue")])
def test_specimens(app,client,monkeypatch,sid,path):
    def baseline(result):
        if sid=="VA-CONF-01":
            return "Referrer-Policy" not in result.headers
        return "internal_fixture_note" in result.json
    assert baseline(client.get(path))
    cli(app,monkeypatch,"scenario",sid,"remediated")
    assert not baseline(client.get(path))
    assert client.get("/").headers["Referrer-Policy"]=="no-referrer"
    assert "internal_fixture_note" not in client.get("/api/products").json[0]
    cli(app,monkeypatch,"scenario",sid,"disabled")
    assert client.get(path).status_code==404


def test_reset(app,shopper,integration,monkeypatch):
    status="/integration/v1/reset-status"
    first=shopper.get(status,headers=integration).json
    write(shopper,"PUT","/api/cart/1",{"quantity":2})
    write(shopper,"POST","/api/orders",{"request_key":str(uuid4())})
    cli(app,monkeypatch,"scenario","VA-API-03","remediated")
    restarted=create_app({"TESTING":True,"DATABASE":app.config["DATABASE"]}).test_client()
    assert restarted.get("/api/products").json[0]["stock"]==28
    cli(app,monkeypatch,"reset")
    assert shopper.get("/api/profile").status_code==401
    assert restarted.get("/api/products").json[0]["stock"]==30
    assert restarted.get(status,headers=integration).json["generation"]==first["generation"]+1
    assert all(r["mode"]=="baseline" for r in restarted.get("/integration/v1/scenarios",headers=integration).json["scenarios"])
    with app.app_context():
        for table in ("users","sessions","orders","cart","lines","limits"):
            assert db().execute(f"SELECT count(*) FROM {table}").fetchone()[0]==0


def test_isolation_configuration():
    cfg=yaml.safe_load((ROOT/"compose.yaml").read_text())
    services=cfg["services"]
    assert cfg["name"]=="vulnarena" and set(services)=={"shop","gateway"}
    assert services["shop"]["network_mode"]=="none" and "ports" not in services["shop"]
    assert services["gateway"]["ports"]==["127.0.0.1:8765:8080"]
    for s in services.values():
        assert s["read_only"] and s["cap_drop"]==["ALL"] and not s.get("privileged")
        assert s["user"].split(":")[0]!="0" and s["security_opt"]==["no-new-privileges:true"]
        assert "env_file" not in s
        environment = s.get("environment") or {}
        assert set(environment) <= {"VULNARENA_RESET_TOKEN"}
        assert all(isinstance(v, str) and "${" in v and ":-}" in v for v in environment.values())
        for vol in s["volumes"]:
            if isinstance(vol,str):
                assert vol.split(":")[0] in cfg["volumes"]
            else:
                assert vol["type"]=="volume" and vol["source"]=="lab_socket" and vol["read_only"]
    assert "lab_data" not in str(services["gateway"]["volumes"])
    assert not any(v and v.get("external") for v in cfg["networks"].values())
    assert cfg["networks"]["front"]["internal"] is True
    # Host publishing attaches only the gateway, through a dedicated bridge
    # network; the shop remains reachable solely inside the internal front.
    assert "publish" in cfg["networks"] and not cfg["networks"]["publish"].get("internal", False)
    assert set(services["gateway"]["networks"]) == {"front", "publish"}
    assert "networks" not in services["shop"]
    nginx=(ROOT/"gateway/nginx.conf").read_text()
    assert "proxy_pass http://shop;" in nginx and "server unix:/run/lab/shop.sock;" in nginx
    assert "default_server" in nginx and "return 421;" in nginx
