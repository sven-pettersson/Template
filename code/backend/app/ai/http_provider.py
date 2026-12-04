"""Shared HTTP helper for providers that talk JSON over HTTP."""

import httpx2 as httpx

from app.ai.base import AIProvider
from app.ai.types import ProviderError


class HTTPProvider(AIProvider):
    default_base_url = ""

    def __init__(self, settings, timeout_seconds, http_client: httpx.Client | None = None):
        super().__init__(settings, timeout_seconds)
        self._http = http_client

    @property
    def base_url(self) -> str:
        return self.settings.base_url or self.default_base_url

    def missing_settings(self) -> list[str]:
        return super().missing_settings() + ([] if self.base_url else ["BASE_URL"])

    def _headers(self) -> dict[str, str]:
        return {}

    def _post(self, path: str, payload: dict) -> dict:
        url = f"{self.base_url}{path}"
        try:
            if self._http is not None:
                response = self._http.post(url, json=payload, headers=self._headers(), timeout=self.timeout_seconds)
            else:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    response = client.post(url, json=payload, headers=self._headers())
        except httpx.TimeoutException as error:
            raise ProviderError(f"{self.type_name} timed out") from error
        except httpx.HTTPError as error:
            raise ProviderError(f"Could not reach {self.type_name}") from error
        if response.status_code >= 400:
            raise ProviderError(f"{self.type_name} returned {response.status_code}")
        try:
            return response.json()
        except ValueError as error:
            raise ProviderError(f"{self.type_name} returned invalid JSON") from error
