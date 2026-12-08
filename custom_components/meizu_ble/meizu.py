"""魅族蓝牙红外遥控器的 Bleak 异步实现。

替代原版基于 bluepy 的同步实现，兼容 Home Assistant 2026.11
（Python 3.13+、Bleak 3.x、HA Bluetooth 集成）。

协议参考：https://github.com/junnikokuki/Meizu-BLE-Thermometer
"""

from __future__ import annotations

import asyncio
from binascii import a2b_hex
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
import logging

from bleak import BleakClient
from bleak.exc import BleakError
from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

_LOGGER = logging.getLogger(__name__)

SERVICE_UUID = "000016f2-0000-1000-8000-00805f9b34fb"
CONNECT_TIMEOUT = 15


class MZBtIr:
    """通过 Bleak 与魅族遥控器通信。"""

    def __init__(
        self, hass: HomeAssistant, mac: str, min_update_interval: int = 300
    ) -> None:
        """初始化。"""
        self.hass = hass
        self.mac = mac.upper()
        self._min_update_interval = timedelta(seconds=max(60, min_update_interval))
        self._lock = asyncio.Lock()
        self._sequence = 0
        self._last_update = None

        self._temperature = None
        self._humidity = None
        self._battery = None
        self._available = False

        self._receive_buffer: list[int] | bool = False
        self._received_packet = 0
        self._total_packet = -1

    @property
    def available(self) -> bool:
        """最近一次通信是否成功。"""
        return self._available

    def temperature(self) -> float:
        """返回温度，未取到时返回 0。"""
        return self._temperature or 0

    def humidity(self) -> float:
        """返回湿度，未取到时返回 0。"""
        return self._humidity or 0

    def voltage(self) -> float:
        """返回电池电压，未取到时返回 0。"""
        return self._battery or 0

    def battery(self) -> int:
        """根据电压估算电量百分比。"""
        value = int((self.voltage() - 2.3) / 1.3 * 100)
        return max(0, min(100, value))

    def _next_sequence(self) -> int:
        """生成递增的包序号。"""
        self._sequence = (self._sequence + 1) % 256
        return self._sequence

    @asynccontextmanager
    async def _connect(self) -> AsyncIterator[BleakClient]:
        """连接到设备，优先使用 HA Bluetooth 已发现的 BLEDevice。"""
        ble_device = bluetooth.async_ble_device_from_address(
            self.hass, self.mac, connectable=True
        )
        client = BleakClient(
            ble_device if ble_device is not None else self.mac,
            timeout=CONNECT_TIMEOUT,
        )
        try:
            await asyncio.wait_for(client.connect(), timeout=CONNECT_TIMEOUT)
            yield client
        finally:
            if client.is_connected:
                await client.disconnect()

    @staticmethod
    def _find_characteristic(client: BleakClient):
        """查找设备的自定义服务特征。"""
        for service in client.services:
            for characteristic in service.characteristics:
                if str(characteristic.uuid).lower() == SERVICE_UUID:
                    return characteristic
        raise BleakError(f"未找到特征 {SERVICE_UUID}")

    async def _write_read(
        self, client: BleakClient, characteristic, payload: bytes
    ) -> bytes:
        """写特征并读回响应。"""
        await client.write_gatt_char(characteristic, payload, response=True)
        return bytes(await client.read_gatt_char(characteristic))

    async def async_update(self, force_update: bool = False) -> bool:
        """读取温湿度与电量。"""
        now = dt_util.utcnow()
        if (
            not force_update
            and self._last_update is not None
            and now - self._last_update < self._min_update_interval
        ):
            return self._available

        async with self._lock:
            try:
                async with self._connect() as client:
                    characteristic = self._find_characteristic(client)
                    sequence = self._next_sequence()

                    data = await self._write_read(
                        client,
                        characteristic,
                        b"\x55\x03" + bytes((sequence,)) + b"\x11",
                    )
                    if len(data) < 8:
                        raise BleakError(f"温湿度响应过短: {data.hex()}")

                    self._temperature = int.from_bytes(data[4:6], "little") / 100.0
                    self._humidity = int.from_bytes(data[6:8], "little") / 100.0

                    sequence = self._next_sequence()
                    data = await self._write_read(
                        client,
                        characteristic,
                        b"\x55\x03" + bytes((sequence,)) + b"\x10",
                    )
                    if len(data) < 5:
                        raise BleakError(f"电量响应过短: {data.hex()}")

                    self._battery = data[4] / 10.0
                    self._last_update = now
                    self._available = True
                    return True
            except (BleakError, OSError, TimeoutError) as err:
                self._available = False
                _LOGGER.warning("读取魅族遥控器 %s 失败: %s", self.mac, err)
                return False

    async def async_send_ir_raw(self, data: str) -> bool:
        """发送 '键码:红外码' 格式的原始数据。"""
        parts = data.strip().split(":", 1)
        if len(parts) != 2:
            _LOGGER.warning("红外码格式错误: %s", data)
            return False
        return await self.async_send_ir(parts[0], parts[1])

    async def async_send_ir(self, key: str, ir_data: str) -> bool:
        """发送红外码。"""
        async with self._lock:
            try:
                async with self._connect() as client:
                    characteristic = self._find_characteristic(client)
                    sequence = self._next_sequence()
                    key_bytes = a2b_hex(key)

                    data = await self._write_read(
                        client,
                        characteristic,
                        b"\x55"
                        + bytes((len(key_bytes) + 3, sequence))
                        + b"\x03"
                        + key_bytes,
                    )
                    if len(data) == 5 and data[4] == 1:
                        return True

                    # 设备内置码未命中，分包发送完整红外码。
                    packet_count = max(1, (len(ir_data) + 29) // 30)
                    packets = [
                        b"\x55"
                        + bytes((len(key_bytes) + 5, sequence))
                        + b"\x00"
                        + bytes((0, packet_count))
                        + key_bytes
                    ]
                    for index in range(packet_count):
                        chunk = ir_data[index * 30 : (index + 1) * 30]
                        chunk_bytes = a2b_hex(chunk)
                        packets.append(
                            b"\x55"
                            + bytes((len(chunk_bytes) + 4, sequence))
                            + b"\x00"
                            + bytes((index,))
                            + chunk_bytes
                        )

                    for packet in packets:
                        await client.write_gatt_char(
                            characteristic, packet, response=True
                        )
                    return True
            except (BleakError, OSError, TimeoutError, ValueError) as err:
                _LOGGER.warning("发送红外码到 %s 失败: %s", self.mac, err)
                return False

    async def async_receive_ir(self, timeout: int = 15) -> bytes | None:
        """学习红外码，返回原始字节；失败返回 None。"""
        async with self._lock:
            self._receive_buffer = []
            self._received_packet = 0
            self._total_packet = -1

            try:
                async with self._connect() as client:
                    characteristic = self._find_characteristic(client)
                    sequence = self._next_sequence()
                    data = await self._write_read(
                        client,
                        characteristic,
                        b"\x55\x03" + bytes((sequence,)) + b"\x05",
                    )
                    if len(data) != 4 or data[3] != 7:
                        return None

                    def on_notification(_characteristic, value: bytearray) -> None:
                        if isinstance(self._receive_buffer, list) and len(value) > 4:
                            if value[3] == 9:
                                if value[4] == 0:
                                    self._total_packet = value[5]
                                    self._receive_buffer = []
                                    self._received_packet += 1
                                elif value[4] == self._received_packet:
                                    self._receive_buffer.extend(value[5:])
                                    self._received_packet += 1
                                else:
                                    self._receive_buffer = False
                                    self._total_packet = -1

                    await client.start_notify(characteristic, on_notification)
                    try:
                        loop = asyncio.get_running_loop()
                        deadline = loop.time() + timeout
                        while (
                            isinstance(self._receive_buffer, list)
                            and self._total_packet >= 0
                            and self._received_packet < self._total_packet
                        ):
                            remaining = deadline - loop.time()
                            if remaining <= 0:
                                break
                            try:
                                await asyncio.wait_for(
                                    asyncio.sleep(0.1), timeout=remaining
                                )
                            except TimeoutError:
                                break
                    finally:
                        await client.stop_notify(characteristic)

                    await client.write_gatt_char(
                        characteristic,
                        b"\x55\x03" + bytes((sequence,)) + b"\x0b",
                        response=True,
                    )
                    await client.write_gatt_char(
                        characteristic,
                        b"\x55\x03" + bytes((sequence,)) + b"\x06",
                        response=True,
                    )

                    if isinstance(self._receive_buffer, list) and self._receive_buffer:
                        return bytes(self._receive_buffer)
                    return None
            except (BleakError, OSError, TimeoutError) as err:
                _LOGGER.warning("学习红外码失败 %s: %s", self.mac, err)
                return None
