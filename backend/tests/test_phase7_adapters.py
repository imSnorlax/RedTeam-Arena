import httpx
import pytest

from app.services.zap import ZapClient, ZapError


def test_zap_adapter_runs_one_request_and_waits_for_passive_queue(monkeypatch):
    monkeypatch.setenv("ZAP_API_KEY", "test-only-secret")
    monkeypatch.setenv("ZAP_API_URL", "http://zap:8080")
    calls = []

    def respond(request):
        calls.append(request)
        path = request.url.path
        if path.endswith("/version/"):
            return httpx.Response(200, json={"version": "2.test"})
        if path.endswith("/newSession/"):
            return httpx.Response(200, json={"Result": "OK"})
        if path.endswith("/accessUrl/"):
            return httpx.Response(200, json={"Result": "OK"})
        if path.endswith("/recordsToScan/"):
            return httpx.Response(200, json={"recordsToScan": "0"})
        if path.endswith("/alerts/"):
            return httpx.Response(200, json={"alerts": []})
        return httpx.Response(404)

    client = httpx.Client(base_url="http://zap:8080", headers={"X-ZAP-API-Key": "test-only-secret"},
                          transport=httpx.MockTransport(respond))
    adapter = ZapClient(client)
    try:
        result = adapter.scan_one_get("http://vulnarena.localhost:8765/")
    finally:
        client.close()
    paths = [request.url.path for request in calls]
    assert result == {"version": "2.test", "alerts": []}
    assert paths.count("/JSON/core/action/accessUrl/") == 1
    assert paths.count("/JSON/pscan/view/recordsToScan/") == 1
    assert paths[-1] == "/JSON/core/view/alerts/"
    assert not any("ascan" in path.lower() or "spider" in path.lower() for path in paths)
    access = next(request for request in calls if request.url.path.endswith("/accessUrl/"))
    assert dict(access.url.params) == {"url": "http://vulnarena.localhost:8765/", "followRedirects": "false"}
    assert all(request.headers["X-ZAP-API-Key"] == "test-only-secret" for request in calls)


def test_zap_adapter_rejects_missing_api_key(monkeypatch):
    monkeypatch.delenv("ZAP_API_KEY", raising=False)
    monkeypatch.setenv("ZAP_API_URL", "http://zap:8080")
    with pytest.raises(ZapError, match="ZAP_API_KEY"):
        ZapClient()
