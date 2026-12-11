"""Minimal, reusable Python client for the Oura API v2.

Install requests with ``python -m pip install requests`` and set
``OURA_ACCESS_TOKEN`` to an OAuth2 access token before running this file.
"""

from __future__ import annotations

import os
from typing import Any, Iterator
from urllib.parse import quote

# "requests" is optional: use the standard-library client when it is not
# available (for example in minimal or restricted environments).
try:
    import importlib

    requests = importlib.import_module("requests")
except (ImportError, ModuleNotFoundError):
    import json
    import urllib.error
    import urllib.parse
    import urllib.request

    requests = None


BASE_URL = "https://api.ouraring.com/v2"
USER_AGENT = os.getenv("OURA_USER_AGENT", "YourAppName/1.0")
COLLECTIONS = {
    "daily_activity", "daily_cardiovascular_age", "daily_readiness",
    "daily_resilience", "daily_sleep", "daily_spo2", "daily_stress",
    "enhanced_tag", "heartrate", "personal_info", "rest_mode_period",
    "ring_battery_level", "ring_configuration", "session", "sleep",
    "sleep_time", "tag", "vO2_max", "workout",
}


class OuraAPIError(RuntimeError):
    """An unsuccessful HTTP response from Oura, including response headers."""

    def __init__(self, status_code: int, details: str, headers: Any) -> None:
        super().__init__(f"Oura API HTTP {status_code}: {details}")
        self.status_code = status_code
        self.headers = headers


class OuraClient:
    """Authenticated access to Oura usercollection routes."""

    def __init__(
        self,
        access_token: str | None = None,
        *,
        user_agent: str = USER_AGENT,
        timeout: float = 30,
        sandbox: bool = False,
    ) -> None:
        token = access_token or os.getenv("OURA_ACCESS_TOKEN")
        if not token:
            raise ValueError("Pass access_token or set OURA_ACCESS_TOKEN.")
        if not user_agent.strip():
            raise ValueError("Oura API requests require a descriptive User-Agent.")

        sandbox_prefix = "/sandbox" if sandbox else ""
        self.url = f"{BASE_URL}{sandbox_prefix}/usercollection"
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {token}",
            "User-Agent": user_agent,
            "Accept": "application/json",
        })

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        response = self.session.get(
            f"{self.url}/{path}", params=params, timeout=self.timeout
        )
        if not response.ok:
            try:
                details = str(response.json())
            except ValueError:
                details = response.text
            raise OuraAPIError(response.status_code, details, response.headers)
        return response.json()

    def collection(self, name: str, **params: Any) -> dict[str, Any]:
        """Return a page from a collection (for example, ``sleep``)."""
        if name not in COLLECTIONS:
            raise ValueError(f"Unsupported collection: {name!r}")
        return self._get(quote(name, safe=""), params or None)

    def document(self, name: str, document_id: str) -> dict[str, Any]:
        """Return a single document from a collection by its ID."""
        if name not in COLLECTIONS or name == "personal_info":
            raise ValueError(f"No document route for collection: {name!r}")
        return self._get(
            f"{quote(name, safe='')}/{quote(document_id, safe='')}"
        )

    def iter_collection(self, name: str, **params: Any) -> Iterator[dict[str, Any]]:
        """Yield all results while following the API's ``next_token`` pages."""
        query = dict(params)
        while True:
            page = self.collection(name, **query)
            yield from page.get("data", [])
            token = page.get("next_token")
            if not token:
                break
            query["next_token"] = token

    def close(self) -> None:
        self.session.close()

    def __enter__(self) -> "OuraClient":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


if __name__ == "__main__":
    # Example historical query; webhooks are recommended for ongoing updates.
    with OuraClient() as oura:
        for sleep_record in oura.iter_collection(
            "sleep", start_date="2023-01-01", end_date="2023-01-07"
        ):
            print(sleep_record)