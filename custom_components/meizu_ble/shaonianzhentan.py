"""兼容原项目的 YAML 读写辅助函数。"""

from __future__ import annotations

import os
from typing import Any

import yaml


def load_yaml(file_path: str) -> dict[str, Any]:
    """读取 YAML，文件不存在时返回空字典。"""
    if not os.path.exists(file_path):
        return {}
    with open(file_path, encoding="utf-8") as file:
        return yaml.safe_load(file) or {}


def save_yaml(file_path: str, data: dict[str, Any]) -> None:
    """写入 YAML。"""
    with open(file_path, "w", encoding="utf-8") as file:
        yaml.safe_dump(dict(data), file, allow_unicode=True, sort_keys=False)
