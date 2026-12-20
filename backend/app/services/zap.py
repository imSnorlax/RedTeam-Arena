"""OWASP ZAP adapter limited to one authorized GET request and passive analysis."""
import time
from urllib.parse import quote

import httpx

from app.core.config import zap_settings


class ZapError(Exception):
    pass


class ZapClient:
    def __init__(self, client: httpx.Client | None = None):
        settings = zap_settings()
        if not settings["api_key"]:
            raise ZapError("ZAP_API_KEY is not configured.")
        self.client = client or httpx.Client(
            base_url=settings["api_url"], timeout=httpx.Timeout(8, connect=3),
            headers={"X-ZAP-API-Key": settings["api_key"], "Accept": "application/json"},
            follow_redirects=False,
        )
        self.owns_client = client is None

    def close(self):
        if self.owns_client:
            self.client.close()

    def _get(self, endpoint: str, params: dict | None = None) -> dict:
        try:
            response = self.client.get(endpoint, params=params)
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ZapError(f"ZAP API request failed ({type(exc).__name__}).") from None
        if not isinstance(data, dict) or "code" in data:
            raise ZapError("ZAP returned an invalid or unsuccessful API response.")
        return data

    def version(self) -> str:
        data = self._get("/JSON/core/view/version/")
        version = data.get("version")
        if not isinstance(version, str) or not version:
            raise ZapError("ZAP did not return its version.")
        return version[:80]

    def scan_one_get(self, target_url: str, timeout_seconds: int = 180) -> dict:
        """Start an isolated session, fetch exactly the scoped URL, wait for passive rules."""
        version = self.version()
        session = f"arena-{int(time.time())}-{quote(target_url, safe='')[:24]}"
        created = self._get("/JSON/core/action/newSession/", {"name": session, "overwrite": "true"})
        if created.get("Result", "OK") != "OK":
            raise ZapError("ZAP could not create an isolated scan session.")
        fetched = self._get("/JSON/core/action/accessUrl/", {
            "url": target_url, "followRedirects": "false",
        })
        if fetched.get("Result", "OK") != "OK":
            raise ZapError("ZAP did not complete the authorized target request.")
        deadline = time.monotonic() + timeout_seconds
        while True:
            queued = self._get("/JSON/pscan/view/recordsToScan/")
            try:
                remaining = int(queued.get("recordsToScan", "-1"))
            except (TypeError, ValueError):
                raise ZapError("ZAP returned an invalid passive scan queue state.") from None
            if remaining == 0:
                break
            if remaining < 0 or time.monotonic() >= deadline:
                raise ZapError("ZAP passive scan did not drain before the timeout.")
            time.sleep(1)
        alerts = self._get("/JSON/core/view/alerts/", {
            "baseurl": target_url, "start": "0", "count": "5000",
        }).get("alerts")
        if not isinstance(alerts, list):
            raise ZapError("ZAP did not return an alerts list.")
        return {"version": version, "alerts": alerts}
