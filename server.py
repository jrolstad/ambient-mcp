#!/usr/bin/env python3
"""Ambient Weather MCP Server — read-only access to Ambient Weather station data."""

import asyncio
import os
import time
from typing import Optional

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

load_dotenv()

mcp = FastMCP("ambient")

CACHE_MAX_AGE = 10 * 60  # 10 minutes; stations report every ~5 min
_cache: dict = {}


def _cache_get(key: str):
    entry = _cache.get(key)
    if entry and (time.time() - entry["ts"]) < CACHE_MAX_AGE:
        return entry["data"]
    return None


def _cache_set(key: str, data) -> None:
    _cache[key] = {"ts": time.time(), "data": data}


async def _fetch_devices() -> list[dict]:
    cached = _cache_get("devices")
    if cached is not None:
        return cached
    from ambient_client import AmbientClient
    result = await AmbientClient().list_devices()
    _cache_set("devices", result)
    return result


@mcp.tool()
async def get_devices() -> list[dict]:
    """
    List all Ambient Weather stations on the account.

    Each device includes its MAC address, station info (name, location, coordinates),
    and the most recent observation in `lastData`. Use the MAC address as the `mac`
    argument for the other tools.
    """
    return await _fetch_devices()


@mcp.tool()
async def get_latest_observation(mac: str) -> Optional[dict]:
    """
    Get the most recent observation for a single weather station.

    Reads from the cached devices response (no extra API call). Use get_devices()
    first to find the MAC address.

    Args:
        mac: The station's MAC address.

    Returns the device's `lastData` payload (temperature, humidity, wind, rain,
    etc.) plus the device's `macAddress` and `info`, or None if the station is
    not on the account.
    """
    devices = await _fetch_devices()
    for device in devices:
        if device.get("macAddress") == mac:
            return {
                "macAddress": device.get("macAddress"),
                "info": device.get("info"),
                "lastData": device.get("lastData"),
            }
    return None


@mcp.tool()
async def get_historical_data(mac: str, days: int = 1) -> list[dict]:
    """
    Get recent historical observations for a single weather station.

    Returns records newest-first. Each day of history is one upstream API call
    (the Ambient Weather API caps a single call at 288 records, ~24 hours at
    5-minute reporting intervals); calls are paginated internally with a 1.1s
    delay between them to respect the 1 req/sec rate limit.

    Args:
        mac: The station's MAC address (from get_devices()).
        days: Number of days of history to fetch (default 1, max 30). A 7-day
            request takes ~8 seconds (7 paginated calls).

    Returns a list of observation records, newest-first.
    """
    capped_days = min(max(int(days), 1), 30)
    key = f"history:{mac}:days={capped_days}"
    cached = _cache_get(key)
    if cached is not None:
        return cached
    from ambient_client import AmbientClient
    client = AmbientClient()
    records: list[dict] = []
    seen: set[int] = set()
    end_ms = int(time.time() * 1000)
    for page in range(capped_days):
        if page > 0:
            await asyncio.sleep(1.1)
        batch = await client.get_device_data(mac, limit=288, end_date_ms=end_ms)
        if not batch:
            break
        for r in batch:
            ts = r.get("dateutc")
            if ts is not None and ts not in seen:
                seen.add(ts)
                records.append(r)
        end_ms = min(r["dateutc"] for r in batch) - 1
    records.sort(key=lambda r: r["dateutc"], reverse=True)
    _cache_set(key, records)
    return records


@mcp.tool()
async def reset_cache() -> str:
    """Clear all cached Ambient Weather data, forcing fresh data on the next request."""
    _cache.clear()
    return "Cache cleared."


if __name__ == "__main__":
    transport = os.environ.get("MCP_TRANSPORT", "stdio")
    if transport == "streamable-http":
        mcp.run(transport="streamable-http")
    else:
        mcp.run()
