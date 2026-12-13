from fastapi import APIRouter, Request, HTTPException
from sqlalchemy.orm import Session
from fastapi import Depends
from app.core.oauth import oauth
from app.database import get_db
from app.models import OAuthAccount, User, Tenant
from app.auth.authservice import create_user_session
from sqlalchemy.exc import IntegrityError
from app.models import OAuthAccount, User, Tenant, UserRole
from app.auth.authschema import GoogleCompleteRegistration
router = APIRouter(
    prefix="/auth/google",
    tags=["Google OAuth"]
)
@router.get("/login")
async def google_login(request: Request):
    redirect_uri = request.url_for("google_callback")

    return await oauth.google.authorize_redirect(
        request,
        redirect_uri
    )

@router.get("/callback", name="google_callback")
async def google_callback(
    request: Request,
    db: Session = Depends(get_db)
):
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
        name = user_info.get("name")
        if not google_sub or not email or not email_verified:
            raise HTTPException(
                status_code=400,
                detail="Google account information is incomplete"
            )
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
            return create_user_session(user, db)

        # New Google identity: proceed to company registration
        existing_user = db.query(User).filter(
            User.email == email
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

        return {
            "message": "Google identity verified. Complete company registration.",
            "email": email,
            "name": name
        }

    except HTTPException:
        raise
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Google authentication failed"
        )
@router.post("/complete-registration")
def complete_google_registration(
    data: GoogleCompleteRegistration,
    request: Request,
    db: Session = Depends(get_db)
):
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
        User.email == email
    ).first()

    if existing_oauth or existing_user:
        request.session.pop("google_registration", None)
        raise HTTPException(
            status_code=409,
            detail="An account with this Google identity or email already exists."
        )

    #check if the vendor with the domain exist of not
    existing_tenant = db.query(Tenant).filter(
        Tenant.domain_name == data.domain_name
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
            domain_name=data.domain_name
        )

        db.add(tenant)
        db.flush()

        #creates user admin
        user = User(
            tenant_id=tenant.id,
            name=name,
            email=email,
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
            email=email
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
