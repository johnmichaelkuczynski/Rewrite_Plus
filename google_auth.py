"""
Google OAuth 2.0 login — Python/Flask port of the canonical server/auth.ts.

Preserves the same flow and behavior:
- GOOGLE_LOGIN_* env names take priority, then GOOGLE_OAUTH_*, then GOOGLE_*
- Secret sanitization (strips invisible chars/whitespace from copy-paste)
- Per-request callback URL built from the visitor's host, restricted to
  trusted hosts (prevents host-header tampering), with static fallback
- state parameter stored in session for CSRF protection
- prompt=select_account so users get Google's account chooser
- Routes: /auth/google, /api/auth/google, /auth/google/callback,
  /api/auth/google/callback, /api/auth/user, /api/auth/me, /api/auth/logout
- Login-visit recording on every successful sign-in
- App remains fully open; login is optional
"""
import os
import re
import secrets as pysecrets
import logging
from urllib.parse import urlencode

import requests
from flask import Blueprint, request, session, redirect, jsonify

logger = logging.getLogger(__name__)

google_auth = Blueprint("google_auth", __name__)

CALLBACK_PATH = "/auth/google/callback"

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"


def _sanitize_secret(v):
    """Strip invisible characters (NBSP, zero-width, BOM) and whitespace."""
    return re.sub(r"[\u00A0\u200B\u200C\u200D\uFEFF]", "", v or "").strip()


def _client_id():
    return _sanitize_secret(
        os.environ.get("GOOGLE_LOGIN_CLIENT_ID")
        or os.environ.get("GOOGLE_OAUTH_CLIENT_ID")
        or os.environ.get("GOOGLE_CLIENT_ID")
    )


def _client_secret():
    return _sanitize_secret(
        os.environ.get("GOOGLE_LOGIN_CLIENT_SECRET")
        or os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET")
        or os.environ.get("GOOGLE_CLIENT_SECRET")
    )


def google_enabled():
    return bool(_client_id() and _client_secret())


def _trusted_hosts():
    hosts = []
    hosts += [d.strip() for d in os.environ.get("REPLIT_DOMAINS", "").split(",")]
    if os.environ.get("REPLIT_DEV_DOMAIN"):
        hosts.append(os.environ["REPLIT_DEV_DOMAIN"])
    hosts.append("localhost:5000")
    return {h.lower() for h in hosts if h}


def _get_callback_url():
    """Static fallback callback URL (mirrors getCallbackURL())."""
    prod_domain = (os.environ.get("REPLIT_DOMAINS", "").split(",")[0] or "").strip()
    if prod_domain:
        return f"https://{prod_domain}{CALLBACK_PATH}"
    if os.environ.get("REPLIT_DEV_DOMAIN"):
        return f"https://{os.environ['REPLIT_DEV_DOMAIN']}{CALLBACK_PATH}"
    return f"http://localhost:5000{CALLBACK_PATH}"


def _get_request_callback_url():
    """Build callback URL from the host the visitor is actually on,
    trusting only known app domains (mirrors getRequestCallbackURL())."""
    host = (request.headers.get("X-Forwarded-Host") or request.headers.get("Host") or "")
    host = host.split(",")[0].strip().lower()
    if host and host in _trusted_hosts():
        proto = "http" if host.startswith("localhost") else "https"
        return f"{proto}://{host}{CALLBACK_PATH}"
    return _get_callback_url()


def _login_handler():
    if not google_enabled():
        return jsonify({"error": "Google login is not configured"}), 503

    state = pysecrets.token_urlsafe(32)
    session["oauth_state"] = state
    session["oauth_callback_url"] = _get_request_callback_url()

    params = {
        "client_id": _client_id(),
        "redirect_uri": session["oauth_callback_url"],
        "response_type": "code",
        "scope": "openid email profile",
        "prompt": "select_account",
        "state": state,
    }
    return redirect(f"{GOOGLE_AUTH_URL}?{urlencode(params)}")


# Click 1: button links here -> 302 straight to Google's account chooser.
@google_auth.route("/auth/google")
def auth_google():
    return _login_handler()


@google_auth.route("/api/auth/google")
def api_auth_google():
    return _login_handler()


def _callback_handler():
    from app import db
    import models

    error = request.args.get("error")
    if error:
        return redirect("/?error=auth_failed")

    state = request.args.get("state")
    if not state or state != session.pop("oauth_state", None):
        logger.warning("Google OAuth: state mismatch")
        return redirect("/?error=auth_failed")

    code = request.args.get("code")
    if not code:
        return redirect("/?error=auth_failed")

    redirect_uri = session.pop("oauth_callback_url", None) or _get_request_callback_url()

    try:
        token_resp = requests.post(GOOGLE_TOKEN_URL, data={
            "code": code,
            "client_id": _client_id(),
            "client_secret": _client_secret(),
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        }, timeout=15)
        token_resp.raise_for_status()
        access_token = token_resp.json().get("access_token")

        userinfo_resp = requests.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=15,
        )
        userinfo_resp.raise_for_status()
        profile = userinfo_resp.json()

        google_id = profile.get("sub")
        email = profile.get("email")
        display_name = profile.get("name")

        if not google_id:
            raise ValueError("No Google account id in profile response")

        user = models.User.query.filter_by(google_id=google_id).first()

        if not user:
            if email:
                user = models.User.query.filter_by(email=email).first()

            if not user:
                base_username = (email.split("@")[0] if email else f"user_{google_id[:8]}")
                username = base_username
                # Collision-safe username provisioning
                attempt = 0
                while models.User.query.filter_by(username=username).first():
                    attempt += 1
                    username = f"{base_username}_{pysecrets.token_hex(3)}"
                    if attempt > 5:
                        username = f"user_{google_id[:8]}_{pysecrets.token_hex(4)}"
                        break
                user = models.User(
                    username=username,
                    google_id=google_id,
                    email=email,
                    display_name=display_name,
                )
                db.session.add(user)
                db.session.commit()
                logger.info(f"Google OAuth: Created new user {user.id} ({user.username})")
            else:
                user.google_id = google_id
                user.display_name = display_name
                db.session.commit()
        else:
            user.display_name = display_name
            db.session.commit()

        logger.info(f"Google OAuth: Login successful for user {user.id}")

        # Record a login event on every successful sign-in
        try:
            visit = models.LoginVisit(user_id=user.id, email=user.email)
            db.session.add(visit)
            db.session.commit()
        except Exception as visit_err:
            logger.error(f"Failed to record login event: {visit_err}")
            db.session.rollback()

        # Rotate session at login boundary (fixation hardening)
        session.clear()
        session["user_id"] = user.id
        return redirect("/")

    except Exception as e:
        logger.error(f"Google auth error: {e}")
        return redirect("/?error=auth_failed")


# Click 2 happens on Google; the callback lands the user inside the app
@google_auth.route(CALLBACK_PATH)
def auth_google_callback():
    return _callback_handler()


# Legacy alias in case the /api-prefixed URI is registered instead
@google_auth.route("/api/auth/google/callback")
def api_auth_google_callback():
    return _callback_handler()


def current_user():
    import models
    user_id = session.get("user_id")
    if not user_id:
        return None
    return models.User.query.get(user_id)


@google_auth.route("/api/auth/user")
def auth_user():
    user = current_user()
    if user:
        return jsonify({
            "authenticated": True,
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "displayName": user.display_name,
            },
        })
    return jsonify({"authenticated": False, "user": None})


@google_auth.route("/api/auth/me")
def auth_me():
    user = current_user()
    if user:
        return jsonify({
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "displayName": user.display_name,
        })
    return jsonify({"error": "Not authenticated"}), 401


@google_auth.route("/api/auth/logout", methods=["POST"])
def auth_logout():
    session.pop("user_id", None)
    session.clear()
    return jsonify({"success": True})
