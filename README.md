# 魅族智能遥控器 — Home Assistant 2026.11 兼容补丁版

这是一个面向 **Home Assistant Core 2026.11+** 的兼容改造分支。原版集成已多年未维护，依赖的 `bluepy` 和若干旧 API 在现代 HA 上无法工作；本仓库用 HA 自带的 Bleak 重写了蓝牙通信层，并在真实设备和真实 HA 实例上验证通过。

## 出处与致谢

| 项目 | 地址 | 说明 |
|---|---|---|
| 上游原作 | https://github.com/shaonianzhentan/meizu_ble | 原作者 `shaonianzhentan` 的魅族蓝牙遥控器集成；上述仓库与其为同一 commit |
| 蓝牙协议参考 | https://github.com/junnikokuki/Meizu-BLE-Thermometer | 魅族 BLE 温湿度/红外设备协议解析参考 |
| 红外码共享 | https://github.com/shaonianzhentan/meizu_ble/issues/1 | 原项目收集的红外码库 |

- 本仓库**不是**上述项目的官方版本，也不代表原作者提供维护承诺。
- 原始仓库未附带 `LICENSE` 文件；原作者的著作权归其所有。本仓库仅在做兼容改造时保留并沿用原有协议实现、红外码库与文件结构，并在此明确标注来源。
- 适配改造、Bleak 重写与验证由本仓库完成。

## 验证记录

- 目标环境：HA Core **2026.11.2** / Bleak **3.0.2**（Python 3.14）。
- 真机：`68:3E:34:CC:D3:1E`，通过 Bleak 直连读取到温度 26.29 °C、湿度 41.6 %、电压 3.1 V、电量 61 %。
- 已部署到运行中的 HA 2026.11.2，生成 4 个实体：

  | 实体 | 实测状态 |
  |---|---|
  | `remote.mei_zu_zhi_neng_yao_kong_qi` | on |
  | `sensor.mei_zu_zhi_neng_yao_kong_qi_wen_du` | 29.94 °C |
  | `sensor.mei_zu_zhi_neng_yao_kong_qi_shi_du` | 39.76 % |
  | `sensor.mei_zu_zhi_neng_yao_kong_qi_dian_liang` | 61 %（电压 3.1 V） |

- 日志中无集成相关错误。红外码发送/学习未做真机触发测试，以免误控家电。

## 主要改动

| 原版问题 | 本仓库处理 |
|---|---|
| `hass.config_entries.async_setup_platforms()` 已从 HA 移除 | 改为 `await hass.config_entries.async_forward_entry_setups()` |
| 依赖 `bluepy==1.3.0`，现代 HA/Python 无法编译安装 | 改用 HA 自带的 `bleak` 3.x，通过 HA Bluetooth 集成获取 `BLEDevice`；`manifest.json` 中 `requirements` 清空，并声明 `"dependencies": ["bluetooth"]` |
| 使用已不存在的 `DEVICE_CLASS_TEMPERATURE` 等常量 | 改用 `SensorDeviceClass` / `SensorStateClass` / `UnitOfTemperature` |
| 覆盖 `SensorEntity.state` / `unit_of_measurement`（现为 `@final`） | 改用 `_attr_native_value` / `_attr_native_unit_of_measurement` |
| `device_info` 返回普通 dict | 改为 `DeviceInfo` 数据类 |
| 蓝牙阻塞调用直接跑在事件循环 | 全链路改为 `async def`，通过 `asyncio.Lock` 串行化；YAML 读取走 executor |
| 重复添加同一设备无去重 | Config Flow 以 MAC 为 unique_id，自动拒绝重复 |
| 无 strings/translations | 补齐 `strings.json`、`en.json`、`zh-Hans.json` |
| 无法在 UI 改扫描间隔，只能删掉重建条目 | 增加 options flow（`OptionsFlowWithReload`），提交后自动重载条目 |

红外协议、红外码库（`ir.yaml`）和 `MIN_SCAN_INTERVAL=60` 的限制保持与原版一致。

## 前置条件

- HA Core ≥ 2026.11.0（已按 2026.11.2 源码 API 核对）。
- HA 的 **Bluetooth 集成已加载**，且主机有可用的蓝牙适配器。
  - HA OS / 树莓派：通常开箱可用。
  - 容器 / 虚拟机：需把蓝牙适配器（HCI 或 USB）正确映射进容器，并使用 host 网络或必要权限。
- 设备必须是原项目支持的魅族蓝牙红外遥控温湿度传感器，并已知其 MAC 地址。

## 安装

### 方式 A：HACS 自定义存储库

1. `HACS → 集成 → 右上角菜单 → 自定义存储库`
2. 类别选 **Integration**，填入：`https://github.com/spt11cn/meizu_ble_2026`
3. 点击下载并安装，然后重启 HA。
4. **设置 → 设备与服务 → 添加集成**，搜索 **魅族智能遥控器**。
5. 填写名称、MAC 地址、扫描间隔（秒，最小 60），提交。

### 方式 B：直接复制

1. 先备份现有 `/config/custom_components/meizu_ble`。
2. 把本仓库的 `custom_components/meizu_ble` 整个复制到 HA 配置目录，覆盖同名文件。
3. 重启 HA，再按上面第 4、5 步添加集成。

如果之前添加过旧版集成条目，建议先删除旧条目再重新添加，避免旧实体注册表残留。

## 使用说明

- 每添加一台设备会生成 3 个传感器实体：温度、湿度、电量（含电压属性）。
- 会生成 1 个 `remote` 实体。发送命令时调用 `remote.send_command`，`device` 填 `ir.yaml` 中的设备名（如 `小米电视`），`command` 填对应键名（如 `power`）。
- 学习红外码：`remote.learn_command`，收到码后会通过持久通知显示十六进制串。
- 自定义红外码：编辑 `/config/custom_components/meizu_ble/ir.yaml`，格式与原版一致。
- 扫描间隔低于 60 秒会被自动提升到 60 秒，这是设备协议限制。
- 修改扫描间隔：设置 → 设备与服务 → 魅族智能遥控器 → **配置**，填入新的秒数后保存。集成会自动重载，无需重启 HA，也不会丢失实体。

## 故障排查

- 实体一直 `unavailable`：先在 HA 的 **设置 → 设备与服务 → Bluetooth** 中确认适配器存在；再确认设备 MAC 正确且靠近 HA 主机。
- 日志出现 `未找到特征 000016f2-...`：说明连上了但不是目标设备，或设备固件不同。
- 日志出现 `读取...失败: ...`：Bleak 连接失败，通常是蓝牙适配器被占用、距离过远或设备休眠。
- 想回滚：恢复备份的原目录并重启 HA。

## 目录内容

```
custom_components/meizu_ble/
  __init__.py        # 集成入口，修复 config entry 转发
  config_flow.py     # UI 配置，MAC 去重
  const.py
  manifest.json      # dependencies: bluetooth，无 requirements
  sensor.py          # 温度/湿度/电量
  remote.py          # 红外发送与学习
  meizu.py           # Bleak 异步协议实现（替代 bluepy）
  shaonianzhentan.py # YAML 辅助
  ir.yaml            # 沿用原项目红外码库
  meizu_ble.yaml     # 原项目 MQTT 模式配置（本补丁不使用，保留参考）
  strings.json
  translations/{en,zh-Hans}.json
hacs.json
```
