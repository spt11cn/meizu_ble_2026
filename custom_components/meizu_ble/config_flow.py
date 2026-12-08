"""魅族智能遥控器配置流程。"""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import callback

from .const import DEFAULT_NAME, DOMAIN, MIN_SCAN_INTERVAL, SCAN_INTERVAL

DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_NAME, default=DEFAULT_NAME): str,
        vol.Required("mac"): str,
        vol.Required("scan_interval", default=SCAN_INTERVAL): vol.All(
            vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL)
        ),
    }
)


def _current_scan_interval(entry: ConfigEntry) -> int:
    """返回当前生效的扫描间隔，options 优先于初始 data。"""
    return max(
        MIN_SCAN_INTERVAL,
        int(
            entry.options.get(
                "scan_interval",
                entry.data.get("scan_interval", SCAN_INTERVAL),
            )
        ),
    )


class MeizuBleConfigFlow(ConfigFlow, domain=DOMAIN):
    """处理 UI 配置流程。"""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """处理用户手动添加。"""
        if user_input is None:
            return self.async_show_form(step_id="user", data_schema=DATA_SCHEMA)

        mac = user_input["mac"].strip().upper()
        user_input = {**user_input, "mac": mac}

        await self.async_set_unique_id(mac)
        self._abort_if_unique_id_configured()

        return self.async_create_entry(title=user_input[CONF_NAME], data=user_input)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlowWithReload:
        """返回选项流程，HA 2026.11 会在提交后自动重载条目。"""
        return MeizuBleOptionsFlow()


class MeizuBleOptionsFlow(OptionsFlowWithReload):
    """配置扫描间隔等选项，无需删除重建条目。"""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """显示并提交选项表单。"""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        schema = vol.Schema(
            {
                vol.Required(
                    "scan_interval",
                    default=_current_scan_interval(self.config_entry),
                ): vol.All(vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL))
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
