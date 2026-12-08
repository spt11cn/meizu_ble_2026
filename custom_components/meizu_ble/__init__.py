"""魅族智能遥控器集成加载入口。

兼容 Home Assistant 2026.11：使用 async_forward_entry_setups，
不再使用已移除的 async_setup_platforms。
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN, MIN_SCAN_INTERVAL, PLATFORMS, SCAN_INTERVAL
from .meizu import MZBtIr

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """从配置条目加载集成。"""
    mac = entry.data["mac"].upper()
    # options 由 options flow 写入，优先于首次配置时的 data
    scan_interval = max(
        MIN_SCAN_INTERVAL,
        int(
            entry.options.get(
                "scan_interval",
                entry.data.get("scan_interval", SCAN_INTERVAL),
            )
        ),
    )

    client = MZBtIr(hass, mac, min_update_interval=scan_interval)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = client

    # 2026.11 中必须使用 await 的 async_forward_entry_setups
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """卸载配置条目。"""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False

    hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return True
