from pydantic import BaseModel, EmailStr, Field, ConfigDict, field_validator
from typing import Optional, List
import re


def _validate_password_strength(v: str) -> str:
    """统一密码强度校验，注册/重置/改密共用，避免策略不一致"""
    if len(v) < 8:
        raise ValueError("密码至少8位")
    if not re.search(r"[A-Za-z]", v):
        raise ValueError("密码必须包含字母")
    if not re.search(r"\d", v):
        raise ValueError("密码必须包含数字")
    # 检查常见弱密码
    # 统一小写比较，避免混合大小写弱密码绕过
    weak_passwords = {
        "123456", "12345678", "123456789", "1234567890", "password", "password1",
        "password123", "qwerty", "qwerty12", "qwerty123", "abc123", "abc123456",
        "111111", "123123", "admin", "admin123", "letmein", "welcome", "iloveyou",
        "11111111", "00000000", "66666666", "88888888", "aa123456", "passw0rd",
    }
    if v.lower() in weak_passwords:
        raise ValueError("密码过于简单，请使用更强的密码")
    return v


class UserRegister(BaseModel):
    username: str = Field(..., min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_\u4e00-\u9fa5]+$")
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    fingerprint: Optional[str] = Field(None, max_length=255, pattern=r"^[a-zA-Z0-9:_\-\.]*$")

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, v):
        return _validate_password_strength(v)


class UserLogin(BaseModel):
    username: str = Field(..., max_length=50)
    password: str = Field(..., max_length=128)


class LicenseActivate(BaseModel):
    license_key: str = Field(..., min_length=1, max_length=100)


class PaymentCreateOrder(BaseModel):
    plan_type: str = Field(..., pattern=r"^(monthly|quarterly|yearly|lifetime)$")
    payment_method: str = Field(..., pattern=r"^(alipay|wechat)$")


class HeartbeatRequest(BaseModel):
    fingerprint: Optional[str] = Field(None, max_length=255, pattern=r"^[a-zA-Z0-9:_\-\.]*$")
    app_version: str = Field(..., min_length=1, max_length=50, pattern=r"^[\d\.\-a-zA-Z]+$")


class LicenseData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    sig: Optional[str] = Field(None, alias="_sig")
    sig_ver: Optional[int] = Field(None, alias="_sig_ver")
    username: str
    license_type: str
    plan_type: Optional[str] = None
    is_valid: bool
    is_lifetime: bool = False
    is_trial: bool = False
    days_left: int
    membership_type_name: str = ""
    trial_start: Optional[str] = None
    trial_end: Optional[str] = None
    expiry_date: Optional[str] = None
    expires_at: Optional[str] = None
    license_key: Optional[str] = None
    machine_fingerprint: Optional[str] = None
    offline_until: Optional[str] = None


class LoginResponse(BaseModel):
    access_token: str
    license: Optional[LicenseData] = None


class ActivateResponse(BaseModel):
    license: Optional[LicenseData] = None
    expiry_date: Optional[str] = None


class LicenseStatusResponse(BaseModel):
    license: Optional[LicenseData] = None
    reason: Optional[str] = None


class HeartbeatResponse(BaseModel):
    is_valid: bool
    license: Optional[LicenseData] = None
    reason: Optional[str] = None
    timestamp: Optional[float] = None


class OrderResponse(BaseModel):
    order_id: str
    payment_url: Optional[str] = None
    qr_code: Optional[str] = None
    method: Optional[str] = None
    message: Optional[str] = None


class VersionInfo(BaseModel):
    has_update: Optional[bool] = False
    version: Optional[str] = None
    release_date: Optional[str] = None
    changelog: Optional[List[str]] = None
    file_size: Optional[int] = None
    file_hash: Optional[str] = None
    download_url: Optional[str] = None
    priority: Optional[str] = "normal"
    force_update: Optional[bool] = False
    is_active: Optional[bool] = True
    # 增量补丁更新字段
    update_type: Optional[str] = "full"  # full / patch
    patch_url: Optional[str] = None
    patch_hash: Optional[str] = None
    patch_size: Optional[int] = None
    from_version: Optional[str] = None


class TokenData(BaseModel):
    user_id: int
    username: str
    exp: float = 0


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    email: EmailStr
    code: str = Field(..., pattern=r"^\d{6}$")
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_password_strength(cls, v):
        return _validate_password_strength(v)
