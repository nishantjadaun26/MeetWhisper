from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.config import get_settings
from app.db.models import Meeting, User
from app.db.session import get_db

router = APIRouter()
settings = get_settings()


@router.get("/usage")
async def get_user_usage(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    res = await db.execute(
        select(
            func.count(Meeting.id),
            func.coalesce(func.sum(Meeting.duration_seconds), 0.0),
            func.coalesce(func.sum(Meeting.file_size_bytes), 0),
        ).where(
            Meeting.user_id == current_user.id,
            Meeting.is_hidden == False,  # noqa: E712
            Meeting.created_at >= month_start,
        )
    )
    count, total_sec, total_bytes = res.one()
    limit_minutes = (
        settings.PRO_MONTHLY_MINUTES
        if current_user.plan == "pro"
        else settings.FREE_MONTHLY_MINUTES
    )
    return {
        "plan": current_user.plan,
        "billing_enabled": settings.BILLING_ENABLED,
        "monthly_meetings": count,
        "monthly_minutes_used": round(float(total_sec) / 60.0, 1),
        "monthly_minutes_limit": limit_minutes,
        "storage_mb_used": round(float(total_bytes) / (1024 * 1024), 2),
        "storage_mb_limit": settings.MAX_USER_STORAGE_MB,
    }


class CheckoutRequest(BaseModel):
    success_url: str
    cancel_url: str


@router.post("/checkout")
async def create_stripe_checkout(
    payload: CheckoutRequest,
    current_user: User = Depends(get_current_user),
):
    if not settings.BILLING_ENABLED:
        raise HTTPException(
            status_code=503,
            detail="Billing is disabled (BILLING_ENABLED=false). Configure Stripe test keys to enable upgrades.",
        )
    if not settings.STRIPE_SECRET_KEY or not settings.STRIPE_PRO_PRICE_ID:
        raise HTTPException(status_code=500, detail="Stripe is not configured.")

    import stripe
    stripe.api_key = settings.STRIPE_SECRET_KEY
    session = stripe.checkout.Session.create(
        mode="subscription",
        line_items=[{"price": settings.STRIPE_PRO_PRICE_ID, "quantity": 1}],
        customer_email=current_user.email,
        metadata={"user_id": current_user.id},
        success_url=payload.success_url,
        cancel_url=payload.cancel_url,
    )
    return {"checkout_url": session.url, "session_id": session.id}


@router.post("/webhook")
async def stripe_webhook(request: Request, db: AsyncSession = Depends(get_db)):
    if not settings.BILLING_ENABLED:
        return {"status": "ignored", "reason": "billing_disabled"}
    sig = request.headers.get("stripe-signature", "")
    raw_body = await request.body()
    import stripe
    stripe.api_key = settings.STRIPE_SECRET_KEY
    try:
        event = stripe.Webhook.construct_event(raw_body, sig, settings.STRIPE_WEBHOOK_SECRET)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid Stripe signature")

    if event["type"] == "checkout.session.completed":
        user_id = event["data"]["object"].get("metadata", {}).get("user_id")
        if user_id:
            res = await db.execute(select(User).where(User.id == user_id))
            user = res.scalar_one_or_none()
            if user:
                user.plan = "pro"
                await db.commit()
    return {"status": "ok"}
