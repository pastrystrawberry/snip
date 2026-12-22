"""Register Google's OIDC discovery metadata and requested identity scopes.

The provider URL supplies endpoints and signing metadata to Authlib; the app
requests OpenID identity, email, and profile claims, then applies its own tenant
and role policy after the callback.
"""

import os
from authlib.integrations.starlette_client import OAuth
from dotenv import load_dotenv
from pathlib import Path
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
oauth = OAuth()

oauth.register(
    name="google",
    client_id=os.getenv("GOOGLE_CLIENT_ID"),
    client_secret=os.getenv("GOOGLE_CLIENT_SECRET"),
    server_metadata_url=(
        "https://accounts.google.com/.well-known/openid-configuration"
    ),
    client_kwargs={
        "scope": "openid email profile"
    }
)