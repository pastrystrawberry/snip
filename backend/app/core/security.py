
"""Password hashing and SNIP access-JWT signing primitives.

Routes and auth services use these helpers rather than handling crypto inline;
the signing key is mandatory at import time and must remain server-side.
"""

import os
from datetime import datetime, timedelta, timezone

import bcrypt
from jose import jwt
from dotenv import load_dotenv
load_dotenv()
SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
)
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY is missing from .env")


#hashshing

def hash_password(password: str) -> str:
    """Hash a password with a fresh bcrypt salt; never store the raw secret."""
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(
        password.encode("utf-8"),
        salt
    )

    return hashed.decode("utf-8")


def verify_password(
    plain_password: str,
    hashed_password: str
) -> bool:
    """Compare a submitted password with its bcrypt hash without re-hashing it."""
    return bcrypt.checkpw(
        plain_password.encode("utf-8"),
        hashed_password.encode("utf-8")
    )


#to create access token
def create_access_token(user) -> str:
    """Issue a short-lived SNIP JWT carrying subject, tenant, role, and expiry.

    The token is signed with the configured server key and algorithm. Route
    dependencies still resolve the account from the database, so claims do not
    by themselves grant access to disabled or cross-tenant records.
    """

    expire = datetime.now(timezone.utc) + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": str(user.id),
        "tenant_id": user.tenant_id,
        "role": user.role.value,
        "exp": expire
    }

    token = jwt.encode(
        payload,
        SECRET_KEY,
        algorithm=ALGORITHM
    )

    return token
