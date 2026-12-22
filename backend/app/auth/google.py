"""Google OAuth callback and short-lived browser-to-SNIP session handoff.

Authlib performs the provider redirect and authorization-code exchange. This
module maps the returned Google subject to a local OAuthAccount, then issues
SNIP-owned tokens; Google identity does not supply SNIP tenant or role grants.
"""

import os
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Request, HTTPException, Depends
from fastapi.responses import RedirectResponse
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.core.oauth import oauth
from app.database import get_db
from app.models import AuthSession, OAuthAccount, User, Tenant, UserRole
from app.auth.authservice import create_user_session
from sqlalchemy.exc import IntegrityError
from app.auth.authschema import GoogleCompleteRegistration

router = APIRouter(
    prefix="/auth/google",
    tags=["Google OAuth"]
)


def _frontend_url():
    """Return the configured SPA origin used for OAuth callback redirects."""
    return os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")


def _google_redirect_uri():
    """Resolve the exact callback URI registered with the Google OAuth client."""
    return os.getenv(
        "GOOGLE_REDIRECT_URI",
        f"{_frontend_url()}/api/auth/google/callback"
    )


def _create_google_handoff(user: User, request: Request, db: Session):
    """Store a hashed five-minute exchange code and place the raw code in session.

    This keeps SNIP refresh/access tokens out of the browser redirect URL; the
    SPA must exchange the session-held code once at the backend.
    """
    handoff_code = secrets.token_urlsafe(32)
    db.add(AuthSession(
        user_id=user.id,
        refresh_token_hash=hashlib.sha256(handoff_code.encode()).hexdigest(),
        expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=5)
    ))
    db.commit()
    request.session["google_handoff"] = handoff_code


@router.get("/status")
def google_status():
    """Expose OAuth configuration readiness and the redirect URI to the SPA."""
    return {
        "enabled": bool(
            os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET")
        ),
        "redirect_uri": _google_redirect_uri()
    }


@router.get("/login")
async def google_login(request: Request):
    """Begin Authlib's authorization-code flow and redirect the browser to Google."""
    if not (os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET")):
        raise HTTPException(
            status_code=503,
            detail="Google sign-in is not configured."
        )
    return await oauth.google.authorize_redirect(
        request,
        _google_redirect_uri()
    )

@router.get("/callback", name="google_callback")
async def google_callback(
    request: Request,
    db: Session = Depends(get_db)
):
    """Exchange Google's callback, resolve or stage identity, and redirect to UI.

    Existing provider subjects are checked against active SNIP user/tenant rows.
    New subjects are held in the signed server-side session until the user
    submits company details; an existing email is not silently linked.
    """
    try:
        token = await oauth.google.authorize_access_token(request)
        user_info = token.get("userinfo")
        if not user_info:
            raise HTTPException(
                status_code=400,
                detail="Google identity verification failed"
            )
        google_sub = user_info.get("sub")
        email = user_info.get("email")
        email_verified = user_info.get("email_verified")
        if not google_sub or not email or not email_verified:
            raise HTTPException(
                status_code=400,
                detail="Google account information is incomplete"
            )
        name = user_info.get("name") or user_info.get("given_name") or email.split("@")[0]
        oauth_account = db.query(OAuthAccount).filter(
            OAuthAccount.provider == "google",
            OAuthAccount.provider_user_id == google_sub
        ).first()
        # Existing Google-linked account
        if oauth_account:
            user = db.query(User).filter(
                User.id == oauth_account.user_id
            ).first()
            if not user or not user.is_active:
                raise HTTPException(
                    status_code=403,
                    detail="User account is inactive"
                )
            tenant = db.query(Tenant).filter(
                Tenant.id == user.tenant_id
            ).first()
            if not tenant or not tenant.is_active:
                raise HTTPException(
                    status_code=403,
                    detail="Company account is inactive"
                )
            _create_google_handoff(user, request, db)
            return RedirectResponse(f"{_frontend_url()}/?oauth=complete", status_code=303)

        # New Google identity: proceed to company registration
        existing_user = db.query(User).filter(
            func.lower(User.email) == email.strip().lower()
        ).first()

        if existing_user:
            raise HTTPException(
                status_code=409,
                detail="An account with this email already exists. Sign in using your existing authentication method."
            )

        request.session["google_registration"] = {
            "google_sub": google_sub,
            "email": email,
            "name": name
        }

        return RedirectResponse(f"{_frontend_url()}/?oauth=register", status_code=303)

    except HTTPException:
        request.session.pop("google_registration", None)
        request.session.pop("google_handoff", None)
        return RedirectResponse(f"{_frontend_url()}/?oauth=error", status_code=303)
    except Exception:
        db.rollback()
        request.session.pop("google_registration", None)
        request.session.pop("google_handoff", None)
        return RedirectResponse(f"{_frontend_url()}/?oauth=error", status_code=303)


@router.post("/session")
def consume_google_session(request: Request, db: Session = Depends(get_db)):
    """Consume the one-time handoff and exchange it for SNIP access/refresh tokens."""
    handoff_code = request.session.pop("google_handoff", None)
    if not handoff_code:
        raise HTTPException(
            status_code=401,
            detail="Google sign-in session expired. Please try again."
        )
    handoff = db.query(AuthSession).filter(
        AuthSession.refresh_token_hash == hashlib.sha256(
            handoff_code.encode()
        ).hexdigest(),
        AuthSession.revoked_at.is_(None),
        AuthSession.expires_at > datetime.now(timezone.utc).replace(tzinfo=None)
    ).with_for_update().first()
    if not handoff:
        raise HTTPException(
            status_code=401,
            detail="Google sign-in session expired. Please try again."
        )
    user = db.query(User).filter(
        User.id == handoff.user_id,
        User.is_active.is_(True)
    ).first()
    if not user:
        handoff.revoked_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.commit()
        raise HTTPException(status_code=401, detail="User account is inactive.")
    tenant = db.query(Tenant).filter(
        Tenant.id == user.tenant_id,
        Tenant.is_active.is_(True)
    ).first()
    if not tenant:
        handoff.revoked_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.commit()
        raise HTTPException(status_code=403, detail="Company account is inactive.")

    handoff.revoked_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    return create_user_session(user, db)


@router.get("/registration-session")
def google_registration_session(request: Request):
    """Return staged identity details without exposing the provider subject."""
    google_data = request.session.get("google_registration")
    if not google_data:
        raise HTTPException(
            status_code=401,
            detail="Google registration session expired. Please try again."
        )
    return {
        "email": google_data.get("email"),
        "name": google_data.get("name")
    }


@router.post("/complete-registration")
def complete_google_registration(
    data: GoogleCompleteRegistration,
    request: Request,
    db: Session = Depends(get_db)
):
    """Create a tenant, admin, and provider-subject link from staged Google data."""
    #retrive google sessiosn
    google_data = request.session.get("google_registration")

    if not google_data:
        raise HTTPException(
            status_code=401,
            detail="Google verification session expired. Please sign in again."
        )

    google_sub = google_data.get("google_sub")
    email = google_data.get("email")
    name = google_data.get("name")
    if not google_sub or not email or not name:
        request.session.pop("google_registration", None)
        raise HTTPException(
            status_code=400,
            detail="Invalid Google registration session."
        )
    # to check if the account does not exist prev
    existing_oauth = db.query(OAuthAccount).filter(
        OAuthAccount.provider == "google",
        OAuthAccount.provider_user_id == google_sub
    ).first()

    existing_user = db.query(User).filter(
        func.lower(User.email) == email.strip().lower()
    ).first()

    if existing_oauth or existing_user:
        request.session.pop("google_registration", None)
        raise HTTPException(
            status_code=409,
            detail="An account with this Google identity or email already exists."
        )

    #check if the vendor with the domain exist of not
    domain_name = data.domain_name.strip().lstrip("@").lower()
    existing_tenant = db.query(Tenant).filter(
        func.lower(Tenant.domain_name) == domain_name
    ).first()

    if existing_tenant:
        raise HTTPException(
            status_code=409,
            detail="This company domain is already registered."
        )

    try:
        # creates teh tenanant
        tenant = Tenant(
            company_name=data.company_name,
            domain_name=domain_name
        )

        db.add(tenant)
        db.flush()

        #creates user admin
        user = User(
            tenant_id=tenant.id,
            name=name,
            email=email.strip().lower(),
            password_hash=None,
            role=UserRole.admin,
            is_active=True
        )

        db.add(user)
        db.flush()

        # links google account to snip id
        oauth_account = OAuthAccount(
            user_id=user.id,
            provider="google",
            provider_user_id=google_sub,
            email=email.strip().lower()
        )

        db.add(oauth_account)
        db.flush()

        # to create session tokken and refresh token
        result = create_user_session(user, db)

        #to clear google temp reg
        request.session.pop("google_registration", None)

        return result

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="This account or company domain is already registered."
        )

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Google company registration failed."
        )
