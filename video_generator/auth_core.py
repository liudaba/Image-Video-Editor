# -*- coding: utf-8 -*-
"""授权核心模块 - 统一导出层

从 license_manager 导出核心类和函数，供 auth_dialogs.py 使用。
此模块为客户端核心安全模块，由 PyArmor 混淆保护。

模块职责：
- 作为 auth_dialogs.py 的唯一业务逻辑入口
- 导出 LicenseManager 类和验证密钥获取函数
- 隔离 UI 层与底层实现
"""
from video_generator.diagnostics import log_swallowed

from .license_manager import LicenseManager, _get_verify_key_path


def _get_verify_secret() -> str:
    """获取本地许可证验签公钥内容（仅 ECDSA 公钥，不再读取旧版 HMAC 密钥）"""
    pubkey_path = _get_verify_key_path()
    if not pubkey_path:
        return ""
    try:
        with open(pubkey_path, "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception as _diag_exc:
        log_swallowed("auth_core:_get_verify_secret", _diag_exc, "warning")
        return ""


__all__ = ["LicenseManager", "_get_verify_secret"]
