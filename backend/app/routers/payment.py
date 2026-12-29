import logging
from datetime import datetime, timezone
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse, JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import json

from ..database import get_db
from ..models import Order, License, OrderStatus, PlanType, PaymentNotifyLog, validate_order_status_transition
from ..auth import require_admin, get_current_user
from ..schemas import PaymentCreateOrder, OrderResponse
from ..services.payment_service import (
    create_payment_order,
    verify_alipay_notification,
    verify_wechat_notification
)
from ..services.license_service import process_paid_order

logger = logging.getLogger("videogen")
router = APIRouter(prefix="/api/payment", tags=["payment"])


def _check_callback_ip(request: Request) -> bool:
    import ipaddress
    from ..config import settings
    from ..main import _get_real_ip
    allowed_str = settings.PAYMENT_CALLBACK_ALLOWED_IPS
    if not allowed_str or not allowed_str.strip():
        return True
    allowed = [ip.strip() for ip in allowed_str.split(",") if ip.strip()]
    if not allowed:
        return True
    client_ip = _get_real_ip(request)
    try:
        peer = ipaddress.ip_address(client_ip)
    except ValueError:
        return False
    for entry in allowed:
        try:
            if peer in ipaddress.ip_network(entry, strict=False):
                return True
        except ValueError:
            if client_ip == entry:
                return True
    return False


@router.post("/create-order", response_model=OrderResponse, summary="创建支付订单")
async def create_payment_order_route(
    order_data: PaymentCreateOrder,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if order_data.payment_method.lower() not in ["alipay", "wechat"]:
        raise HTTPException(status_code=422, detail="不支持的支付方式")
    
    # 检查用户是否被禁用
    if not current_user.is_active:
        raise HTTPException(status_code=403, detail="账户已被禁用，无法创建订单")
    
    # 检查用户是否已是终身会员，终身会员无需再购买
    license_result = await db.execute(
        select(License).filter(License.user_id == current_user.id)
    )
    existing_license = license_result.scalar_one_or_none()
    if existing_license and existing_license.plan_type == PlanType.LIFETIME:
        raise HTTPException(status_code=400, detail="您已是终身会员，无需再购买")
    
    result = await create_payment_order(
        db,
        current_user.id,
        order_data.plan_type,
        order_data.payment_method,
    )
    
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    
    return OrderResponse(
        order_id=result["order_id"],
        payment_url=result.get("payment_url"),
        qr_code=result.get("qr_code"),
        method=result.get("method"),
        message=result.get("message"),
    )


@router.post("/alipay/qr", summary="创建支付宝扫码支付订单")
async def create_alipay_qr_order(
    order_data: PaymentCreateOrder,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await create_payment_order(
        db,
        current_user.id,
        order_data.plan_type,
        "alipay",
    )
    
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    
    return {
        "order_id": result["order_id"],
        "qr_code": result.get("qr_code"),
        "method": "alipay",
        "message": result.get("message"),
    }


@router.post("/wechat/qr", summary="创建微信扫码支付订单")
async def create_wechat_qr_order(
    order_data: PaymentCreateOrder,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await create_payment_order(
        db,
        current_user.id,
        order_data.plan_type,
        "wechat",
    )
    
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    
    return {
        "order_id": result["order_id"],
        "qr_code": result.get("qr_code"),
        "method": "wechat",
        "message": result.get("message"),
    }


@router.post("/callback/alipay", summary="支付宝回调")
async def alipay_callback(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    # 支付宝异步通知要求成功时返回纯文本 success，失败返回 fail，否则会持续重试
    if not _check_callback_ip(request):
        logger.warning("支付宝回调来源IP未授权")
        return PlainTextResponse("fail")
    form_data = await request.form()
    params = dict(form_data)
    
    if not await verify_alipay_notification(params):
        logger.warning("支付宝回调签名验证失败")
        return PlainTextResponse("fail")
    
    order_no = params.get('out_trade_no')
    if not order_no:
        logger.warning("支付宝回调缺少订单号")
        return PlainTextResponse("fail")
    from ..config import settings as _payment_settings
    if _payment_settings.ALIPAY_APP_ID and params.get('app_id') != _payment_settings.ALIPAY_APP_ID:
        logger.warning("支付宝回调 app_id 不匹配: %s", params.get('app_id'))
        return PlainTextResponse("fail")
    trade_status = params.get('trade_status')
    
    if trade_status in ['TRADE_SUCCESS', 'TRADE_FINISHED']:
        # 先锁定订单行，防止并发回调重复处理
        order_query = select(Order).filter(Order.order_no == order_no).with_for_update()
        result = await db.execute(order_query)
        order = result.scalar_one_or_none()

        # 在订单锁内检查是否已处理过此通知（防止重复激活）
        notify_id = params.get('notify_id') or params.get('trade_no') or ''
        if not notify_id:
            logger.warning("Alipay callback missing notify_id/trade_no for order %s", order_no)
            return PlainTextResponse("fail")
        existing_notify = await db.execute(
            select(PaymentNotifyLog).where(PaymentNotifyLog.notify_id == notify_id)
        )
        if existing_notify.scalar_one_or_none():
            return PlainTextResponse("success")

        if not order:
            logger.error("Alipay callback for unknown order %s", order_no)
            return PlainTextResponse("fail")

        # 已支付：幂等成功；已过期：用户实际已付款，允许补记为已支付并发放授权
        if order.status in (OrderStatus.PENDING, OrderStatus.EXPIRED):
            if not validate_order_status_transition(order.status, OrderStatus.PAID):
                logger.warning(f"Invalid order status transition for order {order_no}: {order.status} -> PAID")
                return PlainTextResponse("fail")
            try:
                paid_amount = Decimal(str(params.get('total_amount', '')))
            except (ValueError, TypeError, ArithmeticError):
                logger.warning("Invalid total_amount in alipay callback for order %s", order_no)
                return PlainTextResponse("fail")
            if paid_amount != order.amount:
                logger.warning(f"Payment amount mismatch for order {order_no}: expected {order.amount}, got {paid_amount}")
                return PlainTextResponse("fail")

            # 仅在所有校验通过后写入幂等日志，避免失败回调毒化重试
            notify_log = PaymentNotifyLog(
                notify_id=notify_id,
                order_no=order_no or "",
                payment_method="alipay",
                raw_data=json.dumps(params, ensure_ascii=False),
            )
            db.add(notify_log)
            await db.flush()

            order.status = OrderStatus.PAID
            order.transaction_id = params.get('trade_no')
            order.paid_at = datetime.now(timezone.utc)
            await db.flush()

            await process_paid_order(db, order, "ALIPAY")

            try:
                await db.commit()
            except Exception as e:
                logger.error(f"Failed to commit alipay callback for order {order_no}: {e}")
                return PlainTextResponse("fail")
        elif order.status != OrderStatus.PAID:
            logger.warning("Alipay callback for order %s in non-payable status %s", order_no, order.status)
            return PlainTextResponse("success")

    return PlainTextResponse("success")


@router.post("/callback/wechat", summary="微信支付回调")
async def wechat_callback(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    body = await request.body()
    headers = request.headers
    is_v3 = any(k.lower().startswith("wechatpay-") for k in headers)

    def _wx_ok():
        if is_v3:
            return JSONResponse({"code": "SUCCESS", "message": "成功"}, status_code=200)
        return PlainTextResponse(
            "<xml><return_code><![CDATA[SUCCESS]]></return_code><return_msg><![CDATA[OK]]></return_msg></xml>",
            media_type="application/xml",
        )

    def _wx_fail(msg: str):
        if is_v3:
            return JSONResponse({"code": "FAIL", "message": msg}, status_code=400)
        return PlainTextResponse(
            f"<xml><return_code><![CDATA[FAIL]]></return_code><return_msg><![CDATA[{msg}]]></return_msg></xml>",
            media_type="application/xml",
        )

    if not _check_callback_ip(request):
        logger.warning("微信支付回调来源IP未授权")
        return _wx_fail("IP未授权")
    
    if not await verify_wechat_notification(headers, body):
        logger.warning("微信支付回调签名验证失败")
        return _wx_fail("签名验证失败")
    
    try:
        data = json.loads(body.decode('utf-8'))
        # 微信支付 V3 回调的 resource 为 AES-256-GCM 加密数据，需解密后获取订单状态
        resource = data.get('resource')
        if isinstance(resource, dict) and resource.get('ciphertext'):
            from ..config import settings
            import base64
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM

            if not settings.WECHAT_API_KEY:
                logger.error("微信支付V3 API密钥未配置，无法解密回调")
                return _wx_fail("支付配置错误")
            try:
                aes_key = settings.WECHAT_API_KEY.encode('utf-8')
                ciphertext = base64.b64decode(resource['ciphertext'])
                nonce = resource['nonce'].encode('utf-8')
                associated_data = resource.get('associated_data', '').encode('utf-8')
                plain = AESGCM(aes_key).decrypt(nonce, ciphertext, associated_data)
                decrypted = json.loads(plain.decode('utf-8'))
                data.update(decrypted)
            except Exception as e:
                logger.warning("微信支付V3回调解密失败: %s", e)
                return _wx_fail("回调数据解密失败")
        elif 'trade_state' not in data and 'out_trade_no' not in data and isinstance(resource, dict):
            for key in ['trade_state', 'out_trade_no']:
                if key in resource and key not in data:
                    data[key] = resource[key]
    except json.JSONDecodeError:
        try:
            from defusedxml.ElementTree import fromstring as safe_fromstring
            root = safe_fromstring(body)
            data = {child.tag: child.text for child in root}
        except Exception:
            logger.warning("微信支付回调数据格式错误")
            return _wx_fail("回调数据格式错误")
    
    order_no = data.get('out_trade_no')
    if not order_no:
        logger.warning("微信支付回调缺少订单号")
        return _wx_fail("缺少订单号")
    trade_state = data.get('trade_state')
    
    if trade_state == 'SUCCESS':
        # 先锁定订单行，防止并发回调重复处理
        order_query = select(Order).filter(Order.order_no == order_no).with_for_update()
        result = await db.execute(order_query)
        order = result.scalar_one_or_none()

        # 在订单锁内检查是否已处理过此通知（防止重复激活）
        wx_notify_id = data.get('transaction_id') or data.get('id') or ''
        if not wx_notify_id:
            logger.warning("WeChat callback missing transaction_id/id for order %s", order_no)
            return _wx_fail("缺少通知ID")
        existing_notify = await db.execute(
            select(PaymentNotifyLog).where(PaymentNotifyLog.notify_id == wx_notify_id)
        )
        if existing_notify.scalar_one_or_none():
            return _wx_ok()

        if not order:
            logger.error("WeChat callback for unknown order %s", order_no)
            return _wx_fail("订单不存在")

        # 已支付：幂等成功；已过期：用户实际已付款，允许补记为已支付并发放授权
        if order.status in (OrderStatus.PENDING, OrderStatus.EXPIRED):
            if not validate_order_status_transition(order.status, OrderStatus.PAID):
                logger.warning(f"Invalid order status transition for order {order_no}: {order.status} -> PAID")
                return _wx_fail("订单状态异常")
            # 金额必须存在且匹配（禁止缺失金额时跳过校验）
            paid_amount_cents = None
            amount_data = data.get('amount')
            if isinstance(amount_data, dict) and amount_data.get('total') is not None:
                try:
                    paid_amount_cents = int(amount_data['total'])
                except (ValueError, TypeError):
                    pass
            elif data.get('total_fee') is not None:
                try:
                    paid_amount_cents = int(data['total_fee'])
                except (ValueError, TypeError):
                    pass
            if paid_amount_cents is None:
                logger.warning("WeChat callback missing amount for order %s", order_no)
                return _wx_fail("缺少支付金额")
            if abs(Decimal(paid_amount_cents) / 100 - Decimal(str(order.amount))) > Decimal('0.01'):
                logger.warning(f"WeChat payment amount mismatch for order {order_no}: expected {order.amount}, got {paid_amount_cents}")
                return _wx_fail("金额不匹配")

            # 仅在所有校验通过后写入幂等日志，避免失败回调毒化重试
            notify_log = PaymentNotifyLog(
                notify_id=wx_notify_id,
                order_no=order_no or "",
                payment_method="wechat",
                raw_data=body.decode('utf-8')[:65535],
            )
            db.add(notify_log)
            await db.flush()

            order.status = OrderStatus.PAID
            order.transaction_id = data.get('transaction_id')
            order.paid_at = datetime.now(timezone.utc)
            await db.flush()

            await process_paid_order(db, order, "WXPAY")

            try:
                await db.commit()
            except Exception as e:
                logger.error(f"Failed to commit wechat callback for order {order_no}: {e}")
                return _wx_fail("数据库提交失败")
        elif order.status != OrderStatus.PAID:
            logger.warning("WeChat callback for order %s in non-payable status %s", order_no, order.status)
            return _wx_ok()
    
    return _wx_ok()


@router.get("/orders", summary="获取订单列表（仅管理员）")
async def list_orders(
    skip: int = 0,
    limit: int = 100,
    current_user=Depends(require_admin),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(Order)
        .offset(skip)
        .limit(limit)
        .order_by(Order.created_at.desc())
    )
    orders = result.scalars().all()

    return {
        "orders": [
            {
                "id": order.id,
                "user_id": order.user_id,
                "order_no": order.order_no,
                "plan_type": order.plan_type.value if hasattr(order.plan_type, 'value') else order.plan_type,
                "payment_method": order.payment_method,
                "amount": order.amount,
                "status": order.status.value if hasattr(order.status, 'value') else order.status,
                "transaction_id": order.transaction_id,
                "paid_at": order.paid_at,
                "created_at": order.created_at
            }
            for order in orders
        ]
    }


@router.get("/order-status/{order_id}", summary="查询订单状态")
async def get_order_status(
    order_id: int,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(Order).where(Order.id == order_id, Order.user_id == current_user.id)
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="订单不存在")
    return {
        "order_id": order.id,
        "order_no": order.order_no,
        "status": order.status.value,
        "plan_type": order.plan_type.value if order.plan_type else None,
        "amount": float(order.amount),
        "paid_at": order.paid_at.isoformat() if order.paid_at else None,
    }


@router.get("/methods", summary="获取支持的支付方式")
async def get_payment_methods():
    from ..services.payment_service import _get_alipay_instance, _get_wechat_client

    alipay_available = _get_alipay_instance() is not None
    wechat_available = _get_wechat_client() is not None

    return {
        "methods": [
            {
                "id": "alipay",
                "name": "支付宝",
                "description": "使用支付宝扫码支付",
                "icon": "alipay",
                "support_qr_code": True,
                "available": alipay_available,
                "unavailable_hint": "在线支付暂未开通，请联系客服购买激活码" if not alipay_available else "",
            },
            {
                "id": "wechat",
                "name": "微信支付",
                "description": "使用微信扫码支付",
                "icon": "wechat",
                "support_qr_code": True,
                "available": wechat_available,
                "unavailable_hint": "在线支付暂未开通，请联系客服购买激活码" if not wechat_available else "",
            },
        ],
        "any_online_available": alipay_available or wechat_available,
    }