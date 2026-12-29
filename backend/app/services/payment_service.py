import os
import time
import json
import hashlib
import logging
from datetime import datetime, timezone
from typing import Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..models import Order, OrderStatus, PlanType

logger = logging.getLogger("videogen")


PLAN_PRICING = {
    "monthly": {"price": 14.9, "name": "月度会员"},
    "quarterly": {"price": 39.9, "name": "季度会员"},
    "yearly": {"price": 129.9, "name": "年度会员"},
    "lifetime": {"price": 219.9, "name": "终身会员"},
}


def generate_order_no() -> str:
    import secrets
    timestamp = int(time.time())
    random_part = secrets.token_hex(4)
    return f"ORD{timestamp}{random_part}"


def calculate_plan_amount(plan_type: PlanType) -> float:
    """根据计划类型计算金额"""
    amounts = {
        PlanType.MONTHLY: 14.9,
        PlanType.QUARTERLY: 39.9,
        PlanType.YEARLY: 129.9,
        PlanType.LIFETIME: 219.9,
    }
    return amounts.get(plan_type, 0.0)


def _get_alipay_instance():
    """获取支付宝实例（依赖 python-alipay-sdk 提供的 alipay.AliPay）"""
    try:
        from alipay import AliPay

        if not settings.ALIPAY_APP_ID or not os.path.exists(settings.ALIPAY_PRIVATE_KEY_PATH):
            return None
        if not os.path.exists(settings.ALIPAY_PUBLIC_KEY_PATH):
            return None

        with open(settings.ALIPAY_PRIVATE_KEY_PATH, "r", encoding="utf-8") as f:
            private_key = f.read()

        with open(settings.ALIPAY_PUBLIC_KEY_PATH, "r", encoding="utf-8") as f:
            public_key = f.read()

        return AliPay(
            appid=settings.ALIPAY_APP_ID,
            app_notify_url=settings.ALIPAY_NOTIFY_URL,
            app_private_key_string=private_key,
            alipay_public_key_string=public_key,
            sign_type="RSA2",
            debug=False,
        )
    except ImportError:
        logger.error("支付宝 SDK 未安装（需要 python-alipay-sdk）")
        return None
    except Exception as e:
        logger.error("支付宝客户端初始化失败: %s", e)
        return None


def _get_wechat_client():
    """获取微信支付客户端（wechatpayv3 2.x API）"""
    try:
        from wechatpayv3 import WeChatPay, WeChatPayType

        mchid = settings.WECHAT_MCH_ID
        apiv3_key = settings.WECHAT_API_KEY
        key_path = settings.WECHAT_KEY_PATH
        appid = getattr(settings, "WECHAT_APP_ID", "")
        if not mchid or not apiv3_key or not key_path or not appid:
            return None
        if not os.path.exists(key_path):
            logger.error("微信支付商户私钥文件不存在: %s", key_path)
            return None

        with open(key_path, "r", encoding="utf-8") as f:
            private_key = f.read()

        # 商户证书序列号：优先取配置，否则从商户证书解析
        cert_serial_no = getattr(settings, "WECHAT_CERT_SERIAL_NO", "")
        if not cert_serial_no and settings.WECHAT_CERT_PATH and os.path.exists(settings.WECHAT_CERT_PATH):
            try:
                from cryptography import x509
                with open(settings.WECHAT_CERT_PATH, "rb") as f:
                    cert = x509.load_pem_x509_certificate(f.read())
                cert_serial_no = format(cert.serial_number, "X")
            except Exception as e:
                logger.error("解析微信支付商户证书序列号失败: %s", e)
                return None
        if not cert_serial_no:
            logger.error("未配置微信支付商户证书序列号（WECHAT_CERT_SERIAL_NO 或 WECHAT_CERT_PATH）")
            return None

        cert_dir = None
        platform_cert = getattr(settings, "WECHAT_PLATFORM_CERT_PATH", "")
        if platform_cert and os.path.exists(platform_cert):
            cert_dir = os.path.dirname(os.path.abspath(platform_cert))

        return WeChatPay(
            wechatpay_type=WeChatPayType.NATIVE,
            mchid=mchid,
            private_key=private_key,
            cert_serial_no=cert_serial_no,
            appid=appid,
            apiv3_key=apiv3_key,
            notify_url=settings.WECHAT_NOTIFY_URL or None,
            cert_dir=cert_dir,
        )
    except ImportError:
        logger.error("微信支付 SDK 未安装（需要 wechatpayv3）")
        return None
    except Exception as e:
        logger.error("微信支付客户端初始化失败: %s", e)
        return None


async def create_order(
    db: AsyncSession, 
    user_id: int, 
    plan_type: PlanType, 
    payment_method: str
) -> Order:
    """创建支付订单"""
    order_no = generate_order_no()
    amount = calculate_plan_amount(plan_type)
    
    order = Order(
        user_id=user_id,
        order_no=order_no,
        plan_type=plan_type,
        payment_method=payment_method,
        amount=amount,
        status=OrderStatus.PENDING,
    )
    
    db.add(order)
    await db.flush()
    
    return order


async def create_alipay_order(order_no: str, plan_type: str, user_id: int) -> Dict[str, Any]:
    """创建支付宝订单（支持扫码支付）"""
    pricing = PLAN_PRICING.get(plan_type.lower())
    if not pricing:
        return {"error": "无效的套餐类型"}
    
    amount = pricing["price"]
    subject = f"短视频生成器-{pricing['name']}"
    
    try:
        alipay = _get_alipay_instance()
        if alipay is None:
            logger.error("Alipay SDK not configured - cannot create real payment order")
            return {"error": "支付宝支付暂未开通，请联系客服"}

        result = alipay.api_alipay_trade_precreate(
            out_trade_no=order_no,
            total_amount=str(amount),
            subject=subject,
            notify_url=settings.ALIPAY_NOTIFY_URL,
        )

        if result.get("code") == "10000":
            return {
                "order_id": order_no,
                "payment_url": None,
                "qr_code": result.get("qr_code"),
                "method": "alipay",
            }
        else:
            logger.error(f"Alipay API error: {result.get('msg')}, sub_msg: {result.get('sub_msg')}")
            return {"error": f"支付宝接口调用失败: {result.get('sub_msg') or result.get('msg')}"}
    except ImportError:
        logger.error("Alipay SDK not installed")
        return {"error": "支付宝支付暂未开通，请联系客服"}
    except Exception as e:
        logger.error(f"Alipay order creation failed: {e}", exc_info=True)
        return {"error": "支付订单创建失败，请稍后重试"}


async def create_wechat_order(order_no: str, plan_type: str, user_id: int) -> Dict[str, Any]:
    """创建微信支付订单（支持扫码支付）"""
    pricing = PLAN_PRICING.get(plan_type.lower())
    if not pricing:
        return {"error": "无效的套餐类型"}
    
    amount = pricing["price"]
    amount_cents = int(amount * 100)
    description = f"短视频生成器-{pricing['name']}"
    
    try:
        wechat = _get_wechat_client()
        if wechat is None:
            logger.error("WeChat Pay SDK not configured - cannot create real payment order")
            return {"error": "微信支付暂未开通，请联系客服"}

        from wechatpayv3 import WeChatPayType

        code, message = wechat.pay(
            description=description,
            out_trade_no=order_no,
            amount={
                "total": amount_cents,
                "currency": "CNY",
            },
            pay_type=WeChatPayType.NATIVE,
            notify_url=settings.WECHAT_NOTIFY_URL or None,
        )

        result = None
        if message:
            try:
                result = json.loads(message)
            except (TypeError, ValueError):
                result = None

        if code == 200 and isinstance(result, dict) and result.get("code_url"):
            return {
                "order_id": order_no,
                "payment_url": None,
                "qr_code": result["code_url"],
                "method": "wechat",
            }
        else:
            logger.error(f"WeChat Pay API error: code={code}, message={message}")
            return {"error": "微信支付接口调用失败，请稍后重试"}
    except ImportError:
        logger.error("WeChat Pay SDK not installed")
        return {"error": "微信支付暂未开通，请联系客服"}
    except Exception as e:
        logger.error(f"WeChat order creation failed: {e}", exc_info=True)
        return {"error": "支付订单创建失败，请稍后重试"}


async def verify_alipay_notification(data: dict) -> bool:
    try:
        alipay = _get_alipay_instance()
        if alipay is None:
            return False

        verify_data = {k: v for k, v in data.items() if k not in ("sign", "sign_type")}
        signature = data.get("sign")
        return alipay.verify(verify_data, signature)
    except Exception as e:
        logger.warning("支付宝签名验证异常: %s", e)
        return False


def _verify_wechat_v3_notification(headers: dict, body: bytes) -> bool:
    """校验微信支付 V3 回调签名（WECHATPAY2-SHA256-RSA2048）"""
    import base64
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding

    cert_path = getattr(settings, "WECHAT_PLATFORM_CERT_PATH", "")
    if not cert_path or not os.path.exists(cert_path):
        logger.error("微信支付V3平台证书未配置，拒绝验签")
        return False

    expected_serial = getattr(settings, "WECHAT_PLATFORM_CERT_SERIAL_NO", "")
    if not expected_serial:
        logger.error("微信支付V3平台证书序列号未配置，拒绝验签")
        return False
    serial_no = str(headers.get("Wechatpay-Serial", ""))
    if serial_no.upper() != expected_serial.upper():
        logger.warning("微信支付V3证书序列号不匹配")
        return False

    timestamp = str(headers.get("Wechatpay-Timestamp", ""))
    nonce = str(headers.get("Wechatpay-Nonce", ""))
    signature = str(headers.get("Wechatpay-Signature", ""))
    if not (timestamp and nonce and signature):
        return False

    try:
        if abs(time.time() - int(timestamp)) > 300:
            logger.warning("微信支付V3回调时间戳超出5分钟窗口")
            return False
    except ValueError:
        return False

    try:
        with open(cert_path, "rb") as f:
            cert = x509.load_pem_x509_certificate(f.read())
        # 校验证书本身的有效期与序列号，防止误配过期/其他商户证书
        now = datetime.now(timezone.utc)
        if now < cert.not_valid_before_utc or now > cert.not_valid_after_utc:
            logger.error("微信支付V3平台证书已过期或未生效")
            return False
        cert_serial = format(cert.serial_number, "X")
        if cert_serial.upper() != expected_serial.upper():
            logger.error("微信支付V3平台证书序列号与配置不一致")
            return False
        message = f"{timestamp}\n{nonce}\n".encode("utf-8") + body + b"\n"
        cert.public_key().verify(  # type: ignore[call-arg]
            base64.b64decode(signature),
            message,
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return True
    except Exception as e:
        logger.warning("微信支付V3签名验证失败: %s", e)
        return False


async def verify_wechat_notification(headers: dict, body: bytes) -> bool:
    """微信支付回调验签：V3 JSON 使用平台证书验签，V2 XML 使用 API 密钥验签"""
    if headers and any(k.lower().startswith("wechatpay-") for k in headers):
        return _verify_wechat_v3_notification(headers, body)

    if not settings.WECHAT_API_KEY:
        return False

    try:
        from defusedxml.ElementTree import fromstring as safe_fromstring

        root = safe_fromstring(body)
        sign_node = root.find(".//sign")
        if sign_node is None:
            return False
        received_sign = sign_node.text

        root.remove(sign_node)
        sorted_elements = sorted(root, key=lambda x: x.tag)
        sign_str = "&".join(
            f"{el.tag}={el.text}" for el in sorted_elements if el.text
        )
        sign_str += f"&key={settings.WECHAT_API_KEY}"
        computed_sign = hashlib.sha256(sign_str.encode("utf-8")).hexdigest().upper()

        import hmac as _hmac
        return _hmac.compare_digest(computed_sign, received_sign)
    except Exception as e:
        logger.warning("微信签名验证异常: %s", e)
        return False


async def create_payment_order(
    db: AsyncSession,
    user_id: int,
    plan_type: str,
    payment_method: str,
) -> Dict[str, Any]:
    """统一创建支付订单接口"""
    # 仅允许付费套餐下单，禁止 trial_15d 等 0 元套餐进入支付流程
    if plan_type.lower() not in PLAN_PRICING:
        return {"error": f"无效的套餐类型: {plan_type}"}
    try:
        plan_type_enum = PlanType(plan_type.lower())
    except ValueError:
        return {"error": f"无效的套餐类型: {plan_type}"}
    order = await create_order(db, user_id, plan_type_enum, payment_method)
    
    if payment_method.lower() == "alipay":
        result = await create_alipay_order(order.order_no, plan_type, user_id)
    elif payment_method.lower() == "wechat":
        result = await create_wechat_order(order.order_no, plan_type, user_id)
    else:
        return {"error": "不支持的支付方式"}
    
    order.payment_url = result.get("payment_url")
    order.qr_code = result.get("qr_code")
    await db.flush()
    await db.commit()
    
    return result