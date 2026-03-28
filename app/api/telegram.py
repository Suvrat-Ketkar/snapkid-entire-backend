"""Telegram Bot webhook endpoints.

This module handles two concerns:
  1. Parent registration — Telegram sends POST updates here when a parent
     opens the bot and shares their phone number. We match the phone to a
     User record and store the `telegram_chat_id` so future photo
     notifications can reach them.

  2. Bot setup helper — a one-time admin endpoint to register the webhook URL
     with Telegram.

Parent registration flow:
  Parent opens t.me/SnapKid_bot → taps /start → bot shows a
  "Share Contact" button → parent shares → Telegram delivers a
  ContactMessage update to this webhook → we save the chat_id.
"""

import hashlib
import hmac
import logging
from typing import Any, Dict, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.database import get_session
from app.core.dependencies import get_current_user
from app.core.phone_utils import normalize_phone
from app.core.settings import settings
from app.models.user import User, UserRole
from app.services.telegram_service import _bot_url

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/telegram", tags=["telegram"])

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

WELCOME_TEXT = (
    "👋 <b>Welcome to SnapKid!</b>\n\n"
    "Tap the button below to register so we can send your child's "
    "school photos directly to you."
)

REGISTERED_TEXT = (
    "✅ <b>You're registered!</b>\n\n"
    "You'll receive photos whenever your child's school shares new memories."
)

ALREADY_REGISTERED_TEXT = (
    "ℹ️ You're already registered. "
    "We'll keep sending photos as they are shared!"
)

NO_ACCOUNT_TEXT = (
    "⚠️ We couldn't find a parent account linked to your phone number.\n"
    "Please contact the school to make sure your phone number is on record."
)


async def _send_message(chat_id: int | str, text: str, reply_markup: Optional[dict] = None) -> None:
    """Send a text message (fire-and-forget, errors only logged)."""
    payload: Dict[str, Any] = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(_bot_url("sendMessage"), json=payload)
    except Exception as exc:
        logger.error("Failed to send Telegram message to %s: %s", chat_id, exc)


def _share_contact_keyboard() -> dict:
    """Inline reply keyboard that asks Telegram to share the user's phone."""
    return {
        "keyboard": [[{"text": "📱 Share my phone number", "request_contact": True}]],
        "one_time_keyboard": True,
        "resize_keyboard": True,
    }


# ---------------------------------------------------------------------------
# Webhook endpoint — called by Telegram for every bot update
# ---------------------------------------------------------------------------

@router.post("/webhook")
async def telegram_webhook(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    """
    Telegram Bot webhook.

    Telegram POSTs every update here. We handle:
    - /start command  → send welcome + contact-share button
    - Contact message → link phone to chat_id in the User table
    """
    # Optional: validate the secret token header set during setWebhook
    secret = settings.TELEGRAM_HTTP_API
    secret_token = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
    if secret_token:
        # If we set a secret during webhook registration, verify it
        expected = hashlib.sha256(secret.encode()).hexdigest()[:32]
        if not hmac.compare_digest(secret_token, expected):
            raise HTTPException(status_code=403, detail="Invalid webhook secret")

    body = await request.json()
    message = body.get("message") or body.get("edited_message")
    if not message:
        # Ignore non-message updates (inline queries, etc.)
        return {"ok": True}

    chat_id = message.get("chat", {}).get("id")

    # --- /start command: greet and ask to share phone ---
    if message.get("text", "").strip().startswith("/start"):
        await _send_message(chat_id, WELCOME_TEXT, reply_markup=_share_contact_keyboard())
        return {"ok": True}

    # --- Contact shared: register the parent ---
    contact = message.get("contact")
    if contact:
        raw_phone: str = contact.get("phone_number", "")
        normalized = normalize_phone(raw_phone)

        if not normalized:
            await _send_message(chat_id, NO_ACCOUNT_TEXT)
            return {"ok": True}

        # Find parent user by phone (normalized comparison)
        result = await session.execute(
            select(User).where(
                User.role == UserRole.PARENT,
                User.is_active == True,  # noqa: E712
            )
        )
        parent_users = result.scalars().all()

        matched: Optional[User] = None
        for u in parent_users:
            if normalize_phone(u.phone) == normalized:
                matched = u
                break

        if not matched:
            await _send_message(chat_id, NO_ACCOUNT_TEXT)
            return {"ok": True}

        str_chat_id = str(chat_id)
        if matched.telegram_chat_id == str_chat_id:
            await _send_message(chat_id, ALREADY_REGISTERED_TEXT)
            return {"ok": True}

        matched.telegram_chat_id = str_chat_id
        await session.commit()
        logger.info("Registered telegram_chat_id=%s for user %s", chat_id, matched.id)
        await _send_message(chat_id, REGISTERED_TEXT)
        return {"ok": True}

    return {"ok": True}


# ---------------------------------------------------------------------------
# Admin helper: register the webhook URL with Telegram (call once)
# ---------------------------------------------------------------------------

@router.post("/setup-webhook")
async def setup_webhook(
    webhook_url: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Register the webhook URL with Telegram.

    Only Global Admins can call this. The `webhook_url` must be a publicly
    accessible HTTPS URL, e.g. https://your-server.com/api/v1/telegram/webhook

    **Telegram requires HTTPS with a valid certificate.**
    """
    user_role = current_user.get("role")
    if user_role not in [UserRole.GLOBAL_ADMIN.value, UserRole.OWNER.value]:
        raise HTTPException(status_code=403, detail="Only Global Admins can set up the webhook")

    if not settings.TELEGRAM_HTTP_API:
        raise HTTPException(status_code=500, detail="TELEGRAM_HTTP_API is not configured")

    # Generate a simple secret token for webhook validation
    secret_token = hashlib.sha256(settings.TELEGRAM_HTTP_API.encode()).hexdigest()[:32]

    payload = {
        "url": webhook_url,
        "secret_token": secret_token,
        "allowed_updates": ["message"],
    }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(_bot_url("setWebhook"), json=payload)
        data = resp.json()
        if not data.get("ok"):
            raise HTTPException(status_code=502, detail=f"Telegram error: {data.get('description')}")
        return {"ok": True, "description": data.get("description"), "webhook_url": webhook_url}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to reach Telegram: {exc}") from exc
