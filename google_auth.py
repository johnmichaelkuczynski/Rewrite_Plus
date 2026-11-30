"""Direct Google OAuth 2.0 sign-in (authorization-code flow). Optional: the app
works fully without signing in; login is never required to use any feature."""
import os
import secrets
import logging
from urllib.parse import urlencode

import requests
from flask import Blueprint, redirect, request, session, url_for, current_app

logger = logging.getLogger(__name__)

google_auth = Blueprint("google_auth", __name__)

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"


def google_login_configured():
    return bool(
        os.environ.get("GOOGLE_CLIENT_ID")
        and os.environ.get("GOOGLE_CLIENT_SECRET")
        and current_app.secret_key
    )


def callback_url():
    base = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")
    path = url_for("google_auth.callback")
    return base + path if base else url_for("google_auth.callback", _external=True)


def current_user():
    """Return the signed-in user, or None for anonymous visitors."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    import models
    return models.User.query.get(user_id)


def is_development():
    """True only inside the Replit development workspace. REPLIT_DEV_DOMAIN exists
    only there; it is absent on Coolify/Docker and in Replit deployments
    (which also set REPLIT_DEPLOYMENT=1)."""
    return bool(os.environ.get("REPLIT_DEV_DOMAIN")) and os.environ.get("REPLIT_DEPLOYMENT") != "1"


DEV_GOOGLE_ID = "dev-workspace-owner"


def _dev_sign_in():
    """Sign in as the workspace owner without Google. Google refuses to load its
    sign-in page inside the development preview, so this is only reachable in development."""
    from app import db
    import models

    user = models.User.query.filter_by(google_id=DEV_GOOGLE_ID).first()
    if not user:
        user = models.User(username=DEV_GOOGLE_ID, google_id=DEV_GOOGLE_ID,
                           display_name="Developer (development preview)")
        db.session.add(user)
        db.session.commit()
    next_path = request.args.get("next", "")
    session.clear()
    session["user_id"] = user.id
    session.permanent = True
    if next_path.startswith("/") and not next_path.startswith("//"):
        return redirect(next_path)
    return redirect(url_for("index"))


@google_auth.route("/auth/google/login")
def login():
    if is_development():
        return _dev_sign_in()
    if not google_login_configured():
        logger.error("Google login requested but GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET or SESSION_SECRET is missing")
        return redirect(url_for("index", login_error="unavailable"))

    state = secrets.token_urlsafe(32)
    session["oauth_state"] = state
    next_path = request.args.get("next", "")
    if next_path.startswith("/") and not next_path.startswith("//"):
        session["login_next"] = next_path
    else:
        session.pop("login_next", None)
    params = {
        "client_id": os.environ["GOOGLE_CLIENT_ID"],
        "redirect_uri": callback_url(),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
    }
    return redirect(f"{GOOGLE_AUTH_URL}?{urlencode(params)}")


@google_auth.route("/auth/google/callback")
def callback():
    from app import db
    import models

    try:
        if request.args.get("error"):
            raise ValueError(f"Google returned error: {request.args.get('error')}")

        expected_state = session.pop("oauth_state", None)
        if not expected_state or request.args.get("state") != expected_state:
            raise ValueError("OAuth state mismatch (possible expired session or cookie not sent)")

        code = request.args.get("code")
        if not code:
            raise ValueError("Missing authorization code")

        token_response = requests.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": os.environ["GOOGLE_CLIENT_ID"],
                "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
                "redirect_uri": callback_url(),
                "grant_type": "authorization_code",
            },
            timeout=15,
        )
        if token_response.status_code != 200:
            raise ValueError(f"Token exchange failed ({token_response.status_code}): {token_response.text[:500]}")
        access_token = token_response.json().get("access_token")

        info_response = requests.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=15,
        )
        if info_response.status_code != 200:
            raise ValueError(f"Userinfo request failed ({info_response.status_code}): {info_response.text[:500]}")
        info = info_response.json()

        google_id = info.get("sub")
        email = info.get("email")
        if not google_id or not email or not info.get("email_verified", False):
            raise ValueError("Google account has no verified email address")

        name = info.get("name") or email.split("@")[0]

        user = models.User.query.filter_by(google_id=google_id).first()
        if not user:
            user = models.User.query.filter_by(email=email).first()
        if user:
            user.google_id = google_id
            user.display_name = name
        else:
            username = email
            if models.User.query.filter_by(username=username).first():
                username = f"google_{google_id}"
            user = models.User(username=username, google_id=google_id,
                               email=email, display_name=name)
            db.session.add(user)
            db.session.flush()

        db.session.add(models.LoginVisit(user_id=user.id, email=email))
        db.session.commit()

        next_path = session.get("login_next")
        session.clear()
        session["user_id"] = user.id
        session.permanent = True
        return redirect(next_path or url_for("index"))
    except Exception:
        from app import db as _db
        _db.session.rollback()
        logger.exception("Google login callback failed")
        return redirect(url_for("index", login_error="failed"))


@google_auth.route("/auth/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("index"))
