from typing import Any

import httpx

from app.core.config import vulnarena_settings


class TrainingProviderError(Exception):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


class VulnArenaProvider:
    """Server-to-server, bearer-authenticated adapter for VulnArena's internal API."""

    def __init__(self, client: httpx.Client | None = None):
        self.settings = vulnarena_settings()
        if not self.settings["api_token"]:
            raise TrainingProviderError("VulnArena integration credentials are not configured.", 503)
        self.client = client or httpx.Client(
            base_url=self.settings["api_url"] + "/",
            headers={"Authorization": f"Bearer {self.settings['api_token']}",
                     "Host": "vulnarena.localhost", "Accept": "application/json"},
            timeout=httpx.Timeout(5.0, connect=2.0), follow_redirects=False,
        )
        self._owns_client = client is None

    def close(self):
        if self._owns_client:
            self.client.close()

    def _get(self, path: str) -> dict[str, Any]:
        try:
            response = self.client.get(path.lstrip("/"))
        except httpx.TimeoutException:
            raise TrainingProviderError("VulnArena did not respond before the connection timeout.", 504) from None
        except httpx.HTTPError:
            raise TrainingProviderError("VulnArena is unreachable on its internal service network.", 503) from None
        if response.status_code == 401:
            raise TrainingProviderError("VulnArena rejected its configured integration credential.", 502)
        if response.status_code >= 400:
            raise TrainingProviderError(f"VulnArena API returned HTTP {response.status_code}.", 502)
        if len(response.content) > 2 * 1024 * 1024:
            raise TrainingProviderError("VulnArena API response exceeded the size limit.", 502)
        try:
            data = response.json()
        except ValueError:
            raise TrainingProviderError("VulnArena returned an invalid JSON response.", 502) from None
        if not isinstance(data, dict):
            raise TrainingProviderError("VulnArena returned an unexpected response shape.", 502)
        return data

    def _post_reset(self, expected_generation: int, confirmation: str) -> dict[str, Any]:
        reset_token = self.settings["reset_token"]
        if not reset_token:
            raise TrainingProviderError("VulnArena reset credential is not configured.", 503)
        try:
            response = self.client.post(
                "reset", json={"expected_generation": expected_generation, "confirmation": confirmation},
                headers={"X-VulnArena-Reset-Token": reset_token, "X-VulnArena-Request": "shop"},
            )
        except httpx.TimeoutException:
            raise TrainingProviderError("VulnArena reset request timed out; check reset status before retrying.", 504) from None
        except httpx.HTTPError:
            raise TrainingProviderError("VulnArena reset endpoint is unreachable.", 503) from None
        if response.status_code >= 400:
            raise TrainingProviderError(f"VulnArena reset returned HTTP {response.status_code}.", 502)
        try:
            return response.json()
        except ValueError:
            raise TrainingProviderError("VulnArena returned an invalid reset response.", 502) from None

    def application_info(self):
        return self._get("/info")

    def scenarios(self):
        data = self._get("/scenarios")
        scenarios = data.get("scenarios")
        if data.get("version") != 1 or not isinstance(scenarios, list):
            raise TrainingProviderError("VulnArena scenario registry has an unsupported format.", 502)
        return scenarios

    def scenario(self, scenario_id: str):
        from urllib.parse import quote
        return self._get(f"scenarios/{quote(scenario_id, safe='-')}")

    def reset_status(self):
        return self._get("/reset-status")

    def reset(self, expected_generation: int, confirmation: str):
        return self._post_reset(expected_generation, confirmation)

    def health(self):
        info = self.application_info()
        status = self.reset_status()
        return {"healthy": info.get("name") == "VulnArena" and status.get("status") == "ready",
                "application": info, "reset_status": status}
