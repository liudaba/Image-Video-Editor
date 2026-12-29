# -*- coding: utf-8 -*-
"""
短视频生成器 - 版本管理模块
统一管理版本号，供自动更新、关于对话框、后端API等使用
支持 version.json 运行时版本覆盖（补丁更新后无需重新打包exe）
"""

import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

logger = logging.getLogger("version")

# P3.3: 版本号与构建号支持构建时注入，不再手工维护
__version__ = os.environ.get("VIDEOGEN_VERSION", "").strip() or "1.0.22"
__app_name__ = "短视频生成器"
__app_name_en__ = "VideoGen"


def _compute_build_number() -> int:
    injected = os.environ.get("VIDEOGEN_BUILD_NUMBER", "").strip()
    if injected.isdigit():
        return int(injected)
    return int(datetime.now().strftime("%Y%m%d%H%M"))


__build_number__ = _compute_build_number()

# 运行时版本文件路径（补丁更新写入此文件）
# 便携版（内嵌Python模式）：version.json 在应用根目录（run.py同级）
# PyInstaller模式：version.json 在exe同级目录
# 开发模式：version.json 在项目根目录
if getattr(sys, "frozen", False):
    _VERSION_JSON_PATH = Path(sys.executable).resolve().parent / "version.json"
else:
    # 先检查是否为便携版（内嵌Python模式）
    _project_root = Path(__file__).resolve().parent.parent
    _embedded_python = _project_root / "python" / "python.exe"
    if _embedded_python.exists():
        # 便携版：version.json 在应用根目录
        _VERSION_JSON_PATH = _project_root / "version.json"
    else:
        # 开发模式：version.json 在项目根目录
        _VERSION_JSON_PATH = _project_root / "version.json"


def _is_valid_version(v: str) -> bool:
    try:
        parts = v.split(".")
        return len(parts) >= 2 and all(p.isdigit() for p in parts)
    except Exception:
        return False


def get_version() -> str:
    """获取运行时版本号，优先读取 version.json（补丁更新后版本号可能已变更）"""
    try:
        if _VERSION_JSON_PATH.exists():
            data = json.loads(_VERSION_JSON_PATH.read_text(encoding="utf-8"))
            runtime_ver = data.get("version", "")
            if runtime_ver and _is_valid_version(runtime_ver):
                return runtime_ver
    except Exception as e:
        logger.debug(f"Failed to read version.json: {e}")
    return __version__


def get_build_number() -> int:
    """获取构建号：优先 version.json（补丁更新注入），其次构建环境变量，最后构建时间戳"""
    try:
        if _VERSION_JSON_PATH.exists():
            data = json.loads(_VERSION_JSON_PATH.read_text(encoding="utf-8"))
            bn = data.get("build_number")
            if bn is not None and str(bn).isdigit():
                return int(bn)
    except Exception as e:
        logger.debug(f"Failed to read build_number from version.json: {e}")
    return __build_number__


