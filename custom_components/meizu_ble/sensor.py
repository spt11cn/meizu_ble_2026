"""魅族智能遥控器温湿度/电量传感器。"""

from __future__ import annotations

from datetime import datetime, timedelta
import logging

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_NAME, PERCENTAGE, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_interval

from .const import DOMAIN, MIN_SCAN_INTERVAL, SCAN_INTERVAL as DEFAULT_SCAN_INTERVAL, VERSION
from .meizu import MZBtIr

_LOGGER = logging.getLogger(__name__)

SENSOR_TEMPERATURE = "temperature"
SENSOR_HUMIDITY = "humidity"
SENSOR_BATTERY = "battery"

SENSOR_TYPES = {
    SENSOR_TEMPERATURE: ("温度", UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE),
    SENSOR_HUMIDITY: ("湿度", PERCENTAGE, SensorDeviceClass.HUMIDITY),
    SENSOR_BATTERY: ("电量", PERCENTAGE, SensorDeviceClass.BATTERY),
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """设置传感器平台。"""
    client: MZBtIr = hass.data[DOMAIN][entry.entry_id]
    name = entry.data[CONF_NAME]
    interval = max(
        MIN_SCAN_INTERVAL,
        int(
            entry.options.get(
                "scan_interval",
                entry.data.get("scan_interval", DEFAULT_SCAN_INTERVAL),
            )
        ),
    )

    entities = [
        MeizuBLESensor(client, sensor_type, name) for sensor_type in SENSOR_TYPES
    ]

    # 首次读取只填充缓存，不提前写状态，避免实体尚未加入平台。
    await client.async_update()
    for entity in entities:
        entity.sync_from_client()

    async_add_entities(entities)

    async def async_update(now: datetime | None = None) -> None:
        """定时读取设备并刷新实体状态。"""
        await client.async_update()
        for entity in entities:
            entity.sync_from_client()
            entity.async_write_ha_state()

    entry.async_on_unload(
        async_track_time_interval(hass, async_update, timedelta(seconds=interval))
    )


class MeizuBLESensor(SensorEntity):
    """魅族遥控器传感器实体。"""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_available = False
    _attr_native_value = None

    def __init__(self, client: MZBtIr, sensor_type: str, device_name: str) -> None:
        """初始化传感器。"""
        self._client = client
        self._sensor_type = sensor_type
        label, unit, device_class = SENSOR_TYPES[sensor_type]

        self._attr_name = label
        self._attr_device_class = device_class
        self._attr_native_unit_of_measurement = unit
        self._attr_unique_id = f"{client.mac}_{sensor_type}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, client.mac)},
            name=device_name,
            manufacturer="Meizu",
            model=client.mac,
            sw_version=VERSION,
            configuration_url="https://github.com/spt11cn/meizu_ble_2026",
        )

    @callback
    def sync_from_client(self) -> None:
        """把客户端缓存值同步到实体。"""
        available = self._client.available
        self._attr_available = available
        if not available:
            self._attr_native_value = None
            return

        if self._sensor_type == SENSOR_TEMPERATURE:
            value = self._client.temperature()
        elif self._sensor_type == SENSOR_HUMIDITY:
            value = self._client.humidity()
        else:
            value = self._client.battery()

        self._attr_native_value = value if value > 0 else None

    @property
    def extra_state_attributes(self) -> dict[str, object] | None:
        """电池实体附带电压与 MAC。"""
        if self._sensor_type != SENSOR_BATTERY or not self._client.available:
            return None
        return {"voltage": self._client.voltage(), "mac": self._client.mac}
