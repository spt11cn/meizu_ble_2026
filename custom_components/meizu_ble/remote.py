"""魅族智能遥控器红外遥控平台。"""

from __future__ import annotations

import logging

from homeassistant.components import persistent_notification
from homeassistant.components.remote import RemoteEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, VERSION
from .meizu import MZBtIr
from .shaonianzhentan import load_yaml

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """设置遥控平台。"""
    client: MZBtIr = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([MeizuRemote(hass, client, entry.data[CONF_NAME])])


class MeizuRemote(RemoteEntity):
    """魅族蓝牙红外遥控器实体。"""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_name = None
    _attr_is_on = True

    def __init__(self, hass: HomeAssistant, client: MZBtIr, device_name: str) -> None:
        """初始化遥控器。"""
        self._hass = hass
        self._client = client
        self._config_file = hass.config.path("custom_components/meizu_ble/ir.yaml")
        self._attr_unique_id = f"{client.mac}_remote"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, client.mac)},
            name=device_name,
            manufacturer="Meizu",
            model=client.mac,
            sw_version=VERSION,
            configuration_url="https://github.com/spt11cn/meizu_ble_2026",
        )

    async def async_turn_on(self, **kwargs) -> None:
        """遥控器始终在线，无需开机。"""

    async def async_turn_off(self, **kwargs) -> None:
        """遥控器始终在线，无需关机。"""

    async def async_send_command(self, command, **kwargs) -> None:
        """发送红外命令。"""
        device = kwargs.get("device", "")
        if not device or not command:
            return

        key = command[0]
        command_list = await self._hass.async_add_executor_job(
            load_yaml, self._config_file
        )
        ir_command = command_list.get(device, {}).get(key, key)

        success = await self._client.async_send_ir_raw(ir_command)
        if not success:
            _LOGGER.warning("红外命令发送失败: %s / %s", device, key)

    async def async_learn_command(self, **kwargs) -> None:
        """学习红外码并通过 persistent notification 显示结果。"""
        data = await self._client.async_receive_ir()
        if data:
            hex_code = data.hex()
            persistent_notification.async_create(
                self._hass,
                f"收到的红外码是：{hex_code}<br><br>建议共享到公共库："
                "https://github.com/shaonianzhentan/meizu_ble/issues/1",
                title="魅族智能遥控器",
                notification_id="meizu_ble_learned_code",
            )
        else:
            persistent_notification.async_create(
                self._hass,
                "录码失败，请靠近设备后重试",
                title="魅族智能遥控器",
                notification_id="meizu_ble_learned_code",
            )
