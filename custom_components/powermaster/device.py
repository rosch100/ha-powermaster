"""Device information shared by the PowerMaster+ platforms."""

from __future__ import annotations

from typing import Any

from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers.device_registry import DeviceInfo

from .client import base_url
from .const import DOMAIN


def text_or_none(value: Any) -> str | None:
    """Return text values; placeholders such as '---' or empty strings become None."""
    if value is None:
        return None
    text = str(value).strip()
    return text if text and text != "---" else None


def device_info(entry: Any, spec: dict[str, Any]) -> DeviceInfo:
    """Device page information from ups/spec (static data, not sensors)."""
    host = entry.data[CONF_HOST]
    return DeviceInfo(
        identifiers={(DOMAIN, host)},
        manufacturer="PowerWalker",
        name=f"PowerMaster {spec['upsModel']}",
        model=text_or_none(spec["upsModel"]),
        model_id=text_or_none(spec["ratingPower"]),
        hw_version=text_or_none(spec["hardwareVersion"]),
        configuration_url=base_url(host, entry.data[CONF_PORT]),
    )
