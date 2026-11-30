"""Stripe subscriptions and the partial-output preview for non-subscribers.

The site is never walled: everyone can use every feature. Visitors who are not
signed-in subscribers receive a percentage of each output (75% of short outputs
sliding down to 30% of long ones) followed by a note inviting them to sign in
with Google and subscribe. Stripe is called directly over HTTPS (no SDK)."""
import hashlib
import hmac
import logging
import math
import os
import re
import time

import requests
from flask import Blueprint, abort, redirect, request, url_for, current_app

from google_auth import current_user

logger = logging.getLogger(__name__)

billing = Blueprint("billing", __name__)

STRIPE_API = "https://api.stripe.com/v1"
ACTIVE_STATUSES = {"active", "trialing"}

# ── Preview (partial output) ────────────────────────────────────────────────

SHORT_WORDS, LONG_WORDS = 200, 3000
SHORT_PCT, LONG_PCT = 0.75, 0.30
PREVIEW_NOTE = (
    "\n\n[Preview: you are seeing part of this response. "
    "To see the rest, sign in with Google and subscribe.]"
)
_WORD_RE = re.compile(r"\S+")


def preview_fraction(total_words):
    """Share of the output shown to non-subscribers, by output length in words."""
    if total_words <= SHORT_WORDS:
        return SHORT_PCT
    if total_words >= LONG_WORDS:
        return LONG_PCT
    t = (math.log(total_words) - math.log(SHORT_WORDS)) / (math.log(LONG_WORDS) - math.log(SHORT_WORDS))
    return SHORT_PCT - (SHORT_PCT - LONG_PCT) * t


def allowed_words(total_words):
    """Words shown out of total_words. Non-decreasing in total_words, so words
    released while streaming never exceed what the final length permits."""
    if total_words <= 0:
        return 0
    return max(1, int(preview_fraction(total_words) * total_words))


def _prefix_end(text, n_words):
    """Character index just after the n-th word of text."""
    if n_words <= 0:
        return 0
    end = 0
    for i, m in enumerate(_WORD_RE.finditer(text), 1):
        end = m.end()
        if i >= n_words:
            break
    return end


def truncate_for_preview(text):
    if not text:
        return text
    total = len(_WORD_RE.findall(text))
    keep = allowed_words(total)
    if keep >= total:
        return text
    return text[:_prefix_end(text, keep)] + PREVIEW_NOTE


def preview_stream(pieces):
    """Wrap a streaming generator, releasing only the preview share live."""
    buffer = ""
    sent = 0
    for piece in pieces:
        buffer += piece
        words = _WORD_RE.findall(buffer)
        # The last word may still be growing; only count complete ones.
        complete = len(words) - (0 if buffer[-1:].isspace() else 1)
        end = _prefix_end(buffer, allowed_words(complete))
        if end > sent:
            yield buffer[sent:end]
            sent = end
    total = len(_WORD_RE.findall(buffer))
    keep = allowed_words(total)
    end = _prefix_end(buffer, keep)
    if end > sent:
        yield buffer[sent:end]
    if keep < total:
        yield PREVIEW_NOTE


def has_full_access(user=None):
    # The development workspace (not the published app) always gets full output,
    # so the owner can test everything without the paywall. Replit sets
    # REPLIT_DEPLOYMENT=1 only in published deployments.
    if os.environ.get("REPLIT_DEPLOYMENT") != "1":
        return True
    user = user if user is not None else current_user()
    return bool(user and user.subscription_status in ACTIVE_STATUSES)


# ── Stripe helpers ──────────────────────────────────────────────────────────

def stripe_configured():
    return bool(os.environ.get("STRIPE_SECRET_KEY") and os.environ.get("STRIPE_PRICE_ID"))


def _stripe(method, path, data=None, params=None):
    response = requests.request(
        method, f"{STRIPE_API}{path}",
        auth=(os.environ["STRIPE_SECRET_KEY"], ""),
        data=data, params=params, timeout=20,
    )
    body = response.json()
    if response.status_code >= 400:
        raise RuntimeError(f"Stripe {method} {path} failed ({response.status_code}): "
                           f"{body.get('error', {}).get('message')}")
    return body


def _public_base():
    base = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")
    return base or request.host_url.rstrip("/")


def _apply_subscription(user, subscription):
    user.stripe_customer_id = subscription.get("customer") or user.stripe_customer_id
    user.stripe_subscription_id = subscription.get("id")
    user.subscription_status = subscription.get("status")


def _user_for_subscription(subscription):
    import models
    user_id = (subscription.get("metadata") or {}).get("user_id")
    if user_id and str(user_id).isdigit():
        user = models.User.query.get(int(user_id))
        if user:
            return user
    customer = subscription.get("customer")
    if customer:
        return models.User.query.filter_by(stripe_customer_id=customer).first()
    return None


def _sync_subscription(subscription_id):
    from app import db
    subscription = _stripe("GET", f"/subscriptions/{subscription_id}")
    user = _user_for_subscription(subscription)
    if not user:
        logger.warning("Stripe subscription %s has no matching user", subscription_id)
        return
    _apply_subscription(user, subscription)
    db.session.commit()
    logger.info("User %s subscription is now %s", user.id, user.subscription_status)


# ── Routes ──────────────────────────────────────────────────────────────────

@billing.route("/billing/checkout")
def checkout():
    """Start a subscription. Anonymous visitors sign in with Google first."""
    user = current_user()
    if not user:
        return redirect(url_for("google_auth.login", next=url_for("billing.checkout")))
    if has_full_access(user):
        return redirect(url_for("index"))
    if not stripe_configured():
        logger.error("Checkout requested but STRIPE_SECRET_KEY or STRIPE_PRICE_ID is missing")
        return redirect(url_for("index", checkout="unavailable"))

    base = _public_base()
    data = {
        "mode": "subscription",
        "line_items[0][price]": os.environ["STRIPE_PRICE_ID"].strip(),
        "line_items[0][quantity]": 1,
        "client_reference_id": str(user.id),
        "metadata[user_id]": str(user.id),
        "subscription_data[metadata][user_id]": str(user.id),
        "allow_promotion_codes": "true",
        "success_url": f"{base}{url_for('billing.success')}?session_id={{CHECKOUT_SESSION_ID}}",
        "cancel_url": f"{base}{url_for('index')}?checkout=cancelled",
    }
    if user.stripe_customer_id:
        data["customer"] = user.stripe_customer_id
    elif user.email:
        data["customer_email"] = user.email
    try:
        session_obj = _stripe("POST", "/checkout/sessions", data=data)
    except Exception:
        logger.exception("Could not create Stripe checkout session")
        return redirect(url_for("index", checkout="failed"))
    return redirect(session_obj["url"], code=303)


@billing.route("/billing/success")
def success():
    """Confirm the payment directly with Stripe so access starts immediately,
    even before the webhook arrives."""
    from app import db
    user = current_user()
    session_id = request.args.get("session_id", "")
    if not user or not session_id.startswith("cs_"):
        return redirect(url_for("index"))
    try:
        checkout_session = _stripe("GET", f"/checkout/sessions/{session_id}",
                                   params={"expand[]": "subscription"})
        if checkout_session.get("client_reference_id") != str(user.id):
            raise ValueError("Checkout session belongs to a different user")
        subscription = checkout_session.get("subscription")
        if isinstance(subscription, dict):
            _apply_subscription(user, subscription)
            db.session.commit()
    except Exception:
        db.session.rollback()
        logger.exception("Could not confirm Stripe checkout session")
        return redirect(url_for("index", checkout="pending"))
    return redirect(url_for("index", checkout="success" if has_full_access(user) else "pending"))


def _verify_signature(payload, header, secret, tolerance=300):
    try:
        pairs = [item.split("=", 1) for item in header.split(",") if "=" in item]
        signatures = [v for k, v in pairs if k.strip() == "v1"]
        timestamp = int(dict((k.strip(), v) for k, v in pairs)["t"])
    except (KeyError, ValueError):
        return False
    if abs(time.time() - timestamp) > tolerance:
        return False
    expected = hmac.new(secret.encode(), f"{timestamp}.".encode() + payload, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, s) for s in signatures)


@billing.route("/api/stripe/webhook", methods=["POST"])
def webhook():
    secret = os.environ.get("STRIPE_WEBHOOK_SECRET")
    payload = request.get_data()
    if not secret or not _verify_signature(payload, request.headers.get("Stripe-Signature", ""), secret):
        logger.warning("Rejected Stripe webhook with missing or invalid signature")
        abort(400)

    event = request.get_json(force=True)
    obj = event.get("data", {}).get("object", {})
    event_type = event.get("type", "")
    try:
        if event_type == "checkout.session.completed":
            from app import db
            import models
            user_id = obj.get("client_reference_id")
            if user_id and user_id.isdigit():
                user = models.User.query.get(int(user_id))
                if user and obj.get("customer"):
                    user.stripe_customer_id = obj["customer"]
                    db.session.commit()
            if obj.get("subscription"):
                _sync_subscription(obj["subscription"])
        elif event_type.startswith("customer.subscription."):
            _sync_subscription(obj["id"])
        elif event_type.startswith("invoice."):
            subscription_id = obj.get("subscription") or (
                ((obj.get("parent") or {}).get("subscription_details") or {}).get("subscription"))
            if subscription_id:
                _sync_subscription(subscription_id)
    except Exception:
        from app import db
        db.session.rollback()
        logger.exception("Stripe webhook %s failed", event_type)
        return {"received": False}, 500
    return {"received": True}
