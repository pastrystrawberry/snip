
"""Authentication and workspace-level dependencies shared by API routers.

The bearer token identifies a candidate user; this module reloads user/tenant
state so revocation by deactivation takes effect without waiting for JWT expiry.
"""

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from jose import jwt, JWTError

from app.database import get_db
from app.models import User, Tenant, UserRole
from app.core.security import SECRET_KEY, ALGORITHM

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/auth/login"
)

def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    """Authenticate a bearer JWT and re-check its user and tenant in PostgreSQL.

    The JWT supplies candidate subject and tenant claims, but the database is
    authoritative for active status. Scoping the lookup by both IDs and
    rejecting disabled accounts centralizes the security check for protected
    routes; malformed, expired, missing, or mismatched identities fail closed.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid authentication credentials",
        headers={"WWW-Authenticate": "Bearer"}
    )
    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )

        user_id = payload.get("sub")
        tenant_id = payload.get("tenant_id")

        if user_id is None or tenant_id is None:
            raise credentials_exception

        user_id = int(user_id)
        tenant_id = int(tenant_id)

        if user_id <= 0 or tenant_id <= 0:
            raise credentials_exception

    except (JWTError, ValueError, TypeError):
        raise credentials_exception

    user = db.query(User).filter(
        User.id == user_id,
        User.tenant_id == tenant_id
    ).first()

    if not user:
        raise credentials_exception

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled"
        )

    tenant = db.query(Tenant).filter(
        Tenant.id == tenant_id
    ).first()

    if not tenant or not tenant.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Company account is disabled"
        )
    return user
def require_workspace_creator(
    current_user: User = Depends(get_current_user)
):
    """Allow workspace-management operations to admins and coordinators only."""
    if current_user.role not in [
        UserRole.admin,
        UserRole.coordinator
    ]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Admins and Coordinators can create workspaces"
        )

    return current_user