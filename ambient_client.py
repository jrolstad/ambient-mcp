"""Ambient Weather REST API client."""

import os
from typing import Optional

import httpx

BASE_URL = "https://rt.ambientweather.net/v1"
TIMEOUT_SECONDS = 15.0


class AmbientClient:
    def __init__(self, app_key: Optional[str] = None, api_key: Optional[str] = None):
        self._app_key = app_key or os.environ["AMBIENT_APP_KEY"]
        self._api_key = api_key or os.environ["AMBIENT_API_KEY"]

    def _auth_params(self) -> dict:
        return {"applicationKey": self._app_key, "apiKey": self._api_key}

    async def list_devices(self) -> list[dict]:
        """GET /devices — list all stations on the account with latest observation in `lastData`."""
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
            resp = await client.get(f"{BASE_URL}/devices", params=self._auth_params())
            resp.raise_for_status()
            return resp.json()

    async def get_device_data(
        self,
        mac: str,
        limit: int = 288,
        end_date_ms: Optional[int] = None,
    ) -> list[dict]:
        """GET /devices/{mac} — historical observations (max 288 records per call, newest-first)."""
        params = self._auth_params()
        params["limit"] = limit
        if end_date_ms is not None:
            params["endDate"] = end_date_ms
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
            resp = await client.get(f"{BASE_URL}/devices/{mac}", params=params)
            resp.raise_for_status()
            return resp.json()
