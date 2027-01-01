import asyncio
import os
import sys
import pytest
import pytest_asyncio
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("JWT_SECRET_KEY", "test-jwt-secret-key-for-unit-tests-only-64chars")
os.environ.setdefault("HMAC_SIGN_KEY", "test-hmac-sign-key-for-unit-tests-only")
os.environ.setdefault("VIDEOGEN_ENV", "test")

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.auth import hash_password, verify_password, create_access_token, get_current_user
from app.services.license_service import (
    sign_license_data, verify_signature,
    create_trial_license, generate_license_key, is_license_expired,
)
from app.models import User, License, LicenseType


@pytest_asyncio.fixture
async def db():
    test_engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session
    await test_engine.dispose()


@pytest.fixture
def sample_user():
    return User(
        id=1,
        username="testuser",
        email="test@example.com",
        hashed_password=hash_password("TestPass123!"),
        is_active=True,
        is_admin=False,
    )


@pytest.fixture
def sample_license():
    return License(
        id=1,
        user_id=1,
        license_type=LicenseType.TRIAL,
        is_valid=True,
    )


class TestAuth:
    def test_hash_password(self):
        hashed = hash_password("mypassword")
        assert hashed != "mypassword"
        assert hashed.startswith("$2b$")

    def test_verify_password_correct(self):
        hashed = hash_password("mypassword")
        assert verify_password("mypassword", hashed) is True

    def test_verify_password_wrong(self):
        hashed = hash_password("mypassword")
        assert verify_password("wrongpassword", hashed) is False

    def test_create_access_token(self):
        token = create_access_token(data={"user_id": 1, "username": "test"})
        assert isinstance(token, str)
        assert len(token) > 20

    @pytest.mark.asyncio
    async def test_get_current_user_valid(self, db, sample_user):
        import types
        db.add(sample_user)
        await db.commit()
        token = create_access_token(data={"user_id": sample_user.id, "username": sample_user.username})
        request = types.SimpleNamespace(cookies={}, headers={})
        credentials = types.SimpleNamespace(credentials=token)
        user = await get_current_user(request=request, credentials=credentials, db=db)
        assert user.username == "testuser"

    @pytest.mark.asyncio
    async def test_get_current_user_invalid_token(self, db):
        import types
        request = types.SimpleNamespace(cookies={}, headers={})
        credentials = types.SimpleNamespace(credentials="invalidtoken")
        with pytest.raises(Exception):
            await get_current_user(request=request, credentials=credentials, db=db)


class TestLicenseService:
    def test_sign_and_verify_signature(self):
        data = {"username": "test", "license_type": "trial", "is_valid": True, "days_left": 7}
        sig, sig_ver = sign_license_data(data)
        signed = dict(data, _sig=sig, _sig_ver=sig_ver)
        assert "_sig" in signed
        assert verify_signature(signed, sig) is True

    def test_verify_signature_tampered(self):
        data = {"username": "test", "license_type": "trial", "is_valid": True, "days_left": 7}
        sig, sig_ver = sign_license_data(data)
        tampered = dict(data, _sig=sig, _sig_ver=sig_ver, days_left=999)
        assert verify_signature(tampered, sig) is False

    def test_verify_signature_missing_sig(self):
        data = {"username": "test", "license_type": "trial"}
        assert verify_signature(data, "") is False

    @pytest.mark.asyncio
    async def test_create_trial_license(self, db):
        license_obj = await create_trial_license(db, user_id=1)
        assert license_obj.user_id == 1
        assert license_obj.license_type == LicenseType.TRIAL
        assert license_obj.is_valid is True
        assert license_obj.trial_start is not None
        assert license_obj.trial_end is not None

    def test_generate_license_key(self):
        import re
        key = generate_license_key()
        assert re.fullmatch(r"[A-Z0-9]{4}(?:-[A-Z0-9]{4}){7}", key)

    def test_generate_license_key_unique(self):
        keys = {generate_license_key() for _ in range(100)}
        assert len(keys) == 100

    def test_is_license_expired_valid_trial(self):
        from datetime import datetime, timezone, timedelta
        license_obj = License(
            user_id=1,
            license_type=LicenseType.TRIAL,
            is_valid=True,
            expiry_date=datetime.now(timezone.utc) + timedelta(days=5),
        )
        assert is_license_expired(license_obj) is False

    def test_is_license_expired_expired_trial(self):
        from datetime import datetime, timezone, timedelta
        license_obj = License(
            user_id=1,
            license_type=LicenseType.TRIAL,
            is_valid=True,
            expiry_date=datetime.now(timezone.utc) - timedelta(days=5),
        )
        assert is_license_expired(license_obj) is True


class TestSchemas:
    def test_user_register_validation(self):
        from app.schemas import UserRegister
        user = UserRegister(username="testuser", email="test@example.com", password="TestPass123!")
        assert user.username == "testuser"
        assert user.email == "test@example.com"

    def test_user_register_short_password(self):
        from pydantic import ValidationError
        from app.schemas import UserRegister
        with pytest.raises(ValidationError):
            UserRegister(username="testuser", email="test@example.com", password="123")

    def test_license_activate_schema(self):
        from app.schemas import LicenseActivate
        data = LicenseActivate(license_key="VG-ABCD-EFGH-IJKL-MNOP")
        assert data.license_key == "VG-ABCD-EFGH-IJKL-MNOP"

    def test_heartbeat_request_schema(self):
        from app.schemas import HeartbeatRequest
        data = HeartbeatRequest(fingerprint="abc123", app_version="2.0.0")
        assert data.fingerprint == "abc123"
        assert data.app_version == "2.0.0"


class TestPaymentService:
    def test_generate_order_no(self):
        from app.services.payment_service import generate_order_no
        order_no = generate_order_no()
        assert order_no.startswith("ORD")
        assert len(order_no) > 10

    def test_generate_order_no_unique(self):
        from app.services.payment_service import generate_order_no
        orders = {generate_order_no() for _ in range(100)}
        assert len(orders) == 100

    @pytest.mark.asyncio
    async def test_verify_alipay_notification_no_instance(self):
        from app.services.payment_service import verify_alipay_notification
        result = await verify_alipay_notification({"sign": "fake", "trade_status": "TRADE_SUCCESS"})
        assert result is False

    @pytest.mark.asyncio
    async def test_verify_wechat_notification_no_key(self):
        from app.services.payment_service import verify_wechat_notification
        result = await verify_wechat_notification({}, b"<xml></xml>")
        assert result is False
