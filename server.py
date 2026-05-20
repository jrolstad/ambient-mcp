#!/usr/bin/env python3
"""Ambient Weather MCP Server — read-only access to Ambient Weather station data."""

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
async def get_historical_data(mac: str, limit: int = 288) -> list[dict]:
    """
    Get recent historical observations for a single weather station.

    Returns records newest-first. The API caps `limit` at 288 records per call
    (~24 hours at 5-minute reporting intervals).

    Args:
        mac: The station's MAC address (from get_devices()).
        limit: Number of records to return (max 288).

    Returns a list of observation records.
    """
    capped = min(max(int(limit), 1), 288)
    key = f"history:{mac}:{capped}"
    cached = _cache_get(key)
    if cached is not None:
        return cached
    from ambient_client import AmbientClient
    end_date_ms = int(time.time() * 1000)
    result = await AmbientClient().get_device_data(mac, limit=capped, end_date_ms=end_date_ms)
    _cache_set(key, result)
    return result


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
