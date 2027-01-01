# -*- coding: utf-8 -*-
"""加密工具模块 - 提供字符串混淆和签名验证功能

用于客户端凭证持久化（密码混淆存储）和配置文件签名验证。
"""

import base64
import os
import sys
import logging

logger = logging.getLogger("crypto_utils")

# 混淆盐值（与 client_store.py 中的完整性哈希盐值配合使用）
_OBFUSCATION_KEY = "VGenCrypto2026_ObfuscationKey"


def obfuscate_string(text: str) -> str:
    """混淆字符串用于安全存储

    使用 XOR 加密 + Base64 编码，防止密码明文存储。

    Args:
        text: 原始字符串

    Returns:
        混淆后的字符串
    """
    if not text:
        return ""

    key_bytes = _OBFUSCATION_KEY.encode("utf-8")
    text_bytes = text.encode("utf-8")

    # XOR 加密：循环使用密钥字节
    encrypted = bytearray(len(text_bytes))
    for i, b in enumerate(text_bytes):
        encrypted[i] = b ^ key_bytes[i % len(key_bytes)]

    # Base64 编码
    return base64.b64encode(bytes(encrypted)).decode("ascii")


def deobfuscate_string(obfuscated: str) -> str:
    """反混淆字符串

    将 obfuscate_string 的输出还原为原始字符串。

    Args:
        obfuscated: 混淆后的字符串

    Returns:
        原始字符串

    Raises:
        ValueError: 如果输入不是有效的混淆字符串
    """
    if not obfuscated:
        return ""

    try:
        key_bytes = _OBFUSCATION_KEY.encode("utf-8")
        encrypted = base64.b64decode(obfuscated)

        # XOR 解密（与加密相同操作）
        decrypted = bytearray(len(encrypted))
        for i, b in enumerate(encrypted):
            decrypted[i] = b ^ key_bytes[i % len(key_bytes)]

        return decrypted.decode("utf-8")
    except Exception as e:
        logger.warning("反混淆失败: %s", e)
        raise ValueError(f"无效的混淆字符串: {e}")


def _find_config_pubkey_path() -> str:
    """查找配置签名校验公钥（打包版只认内置只读资源目录）"""
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(os.path.join(meipass, ".license_verify_pubkey.pem"))
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(sys.executable)
        candidates.append(os.path.join(exe_dir, "_internal", ".license_verify_pubkey.pem"))
    else:
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        candidates.append(os.path.join(root, ".license_verify_pubkey.pem"))
        candidates.append(os.path.join(root, "keys", ".license_verify_pubkey.pem"))
    for path in candidates:
        if os.path.exists(path):
            return path
    return ""


def sign_config_url(api_base_url: str, private_key_path: str = "") -> str:
    """构建端使用 ECDSA 私钥为 api_base_url 生成签名（私钥不随客户端分发）"""
    normalized = (api_base_url or "").strip().rstrip("/")
    if not normalized:
        raise ValueError("api_base_url 不能为空")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates = [private_key_path] if private_key_path else []
    candidates.extend([
        os.path.join(root, "backend", "keys", ".license_sign_private.pem"),
        os.path.join(root, "keys", ".license_sign_private.pem"),
    ])
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    pubkey_path = _find_config_pubkey_path()
    if not pubkey_path:
        raise FileNotFoundError("未找到客户端内置验签公钥，无法确认签名私钥是否匹配")
    with open(pubkey_path, "rb") as f:
        expected_pub = serialization.load_pem_public_key(f.read())
    expected_der = expected_pub.public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    private_key = None
    for key_path in candidates:
        if not key_path or not os.path.exists(key_path):
            continue
        try:
            with open(key_path, "rb") as f:
                candidate = serialization.load_pem_private_key(f.read(), password=None)
            candidate_der = candidate.public_key().public_bytes(
                serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
            )
            if candidate_der == expected_der:
                private_key = candidate
                break
            logger.warning("忽略与内置公钥不匹配的签名私钥: %s", key_path)
        except Exception as e:
            logger.warning("无法读取签名私钥 %s: %s", key_path, e)
    if private_key is None:
        raise FileNotFoundError("未找到与客户端内置公钥匹配的 ECDSA 签名私钥")
    return private_key.sign(normalized.encode("utf-8"), ec.ECDSA(hashes.SHA256())).hex()  # type: ignore[call-arg]


def verify_config_signature(api_base_url: str, signature: str) -> bool:
    """验证 api_base_url 的 ECDSA 签名，防止配置被改写后指向伪造服务器。

    私钥只在构建端，客户端仅持有公钥，无法自行重签。
    """
    normalized = (api_base_url or "").strip().rstrip("/")
    if not normalized or not signature:
        return False

    try:
        pubkey_path = _find_config_pubkey_path()
        if not pubkey_path:
            logger.warning("未找到配置签名公钥，无法校验 api_base_url")
            return False
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        with open(pubkey_path, "rb") as f:
            public_key = serialization.load_pem_public_key(f.read())
        public_key.verify(  # type: ignore[call-arg]
            bytes.fromhex(signature.strip()),
            normalized.encode("utf-8"),
            ec.ECDSA(hashes.SHA256()),
        )
        return True
    except Exception as e:
        logger.warning("配置签名验证异常: %s", e)
        return False


# ==================== 云 API Key 本地加密（Windows DPAPI） ====================
_SECRET_PREFIX = "dpapi:"


def _require_windows():
    return os.name == "nt"


def _dpapi_call(data: bytes, protect: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [
            ("cbData", wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_char)),
        ]

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buffer = ctypes.create_string_buffer(data, len(data))
    blob_in = DATA_BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    blob_out = DATA_BLOB()
    flags = 0x1  # CRYPTPROTECT_UI_FORBIDDEN
    if protect:
        ok = crypt32.CryptProtectData(
            ctypes.byref(blob_in), None, None, None, None, flags, ctypes.byref(blob_out)
        )
    else:
        ok = crypt32.CryptUnprotectData(
            ctypes.byref(blob_in), None, None, None, None, flags, ctypes.byref(blob_out)
        )
    if not ok:
        raise ctypes.WinError()
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def protect_secret(text: str) -> str:
    """加密保存敏感配置（Windows DPAPI，仅当前系统用户可解密）"""
    if not text:
        return ""
    if not _require_windows():
        return text
    try:
        encrypted = _dpapi_call(text.encode("utf-8"), protect=True)
        return _SECRET_PREFIX + base64.b64encode(encrypted).decode("ascii")
    except Exception as e:
        logger.warning("敏感配置加密失败: %s", e)
        return text


def unprotect_secret(stored: str) -> str:
    """解密敏感配置；兼容历史明文值，无法解密时返回空串避免误用"""
    if not stored:
        return ""
    if not stored.startswith(_SECRET_PREFIX):
        return stored
    if not _require_windows():
        logger.warning("非 Windows 环境无法解密 DPAPI 敏感配置")
        return ""
    try:
        raw = base64.b64decode(stored[len(_SECRET_PREFIX):])
        return _dpapi_call(raw, protect=False).decode("utf-8")
    except Exception as e:
        logger.warning("敏感配置解密失败: %s", e)
        return ""
