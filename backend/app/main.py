
"""Compose the FastAPI application and register each feature router.

This module is the backend composition root: it loads configuration before
application imports, owns lifespan cleanup, installs the OAuth session cookie
middleware, and makes router prefixes visible as the public API surface.
Business rules remain in the feature routers and their dependencies.
"""

import os
import asyncio
from pathlib import Path
from contextlib import asynccontextmanager

from dotenv import load_dotenv

# Load environment variables BEFORE importing application modules.
load_dotenv(Path(__file__).resolve().parent / ".env")

from fastapi import FastAPI, Depends
from starlette.middleware.sessions import SessionMiddleware

from app.dependencies import get_current_user
from app.models import User

from app.reports.routes import router as reports_router
from app.urls.share import router as share_router
from app.urls.restore import router as restore_router

from app.messaging.publisher import flush_local_buffer
from app.messaging.connection import close_connection

from app.auth.signup import router as signup_router
from app.auth.signin import router as signin_router
from app.auth.refresh import router as refresh_router
from app.auth.logout import router as logout_router
from app.auth.password_reset import router as password_reset_router
from app.auth.google import router as google_router

from app.workspaces.create import router as workspace_router
from app.workspaces.delete import router as workspace_delete_router
from app.workspaces.get import router as workspace_get_router
from app.workspaces.members import router as workspace_members_router
from app.workspaces.update import router as workspace_update_router

from app.users.create import router as user_create_router
from app.users.get import router as user_get_router
from app.users.update import router as user_update_router

from app.urls import create, get, update, delete, redirect

from app.analytics.clicks import router as analytics_router

from app.tenants.get import router as tenant_get_router
from app.tenants.delete import router as tenant_delete_router

from app.core.storage import create_bucket

from app.invitations.routes import router as invitation_router
from app.notifications.routes import router as notifications_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Prepare shared storage and flush pending in-memory click events on exit."""
    create_bucket()

    buffer_task = asyncio.create_task(flush_local_buffer())

    try:
        yield
    finally:
        buffer_task.cancel()

        try:
            await buffer_task
        except asyncio.CancelledError:
            pass

        await close_connection()


app = FastAPI(
    title="SNIP API",
    description="Multi-tenant SaaS URL Shortener API",
    version="1.0.0",
    lifespan=lifespan
)


# Google OAuth and session middleware
app.include_router(google_router)

session_secret = os.getenv("SESSION_SECRET_KEY")

if not session_secret:
    raise RuntimeError("SESSION_SECRET_KEY is missing")

app.add_middleware(
    SessionMiddleware,
    secret_key=session_secret,
    same_site="lax",
    https_only=os.getenv("ENVIRONMENT") == "production"
)


# Reports
app.include_router(
    reports_router,
    prefix="/reports",
    tags=["Reports"]
)

# Notifications
app.include_router(
    notifications_router,
    prefix="/notifications",
    tags=["Notifications"]
)

# Invitations
app.include_router(
    invitation_router,
    prefix="/invitations",
    tags=["Invitations"]
)

# URL restoration
app.include_router(
    restore_router,
    prefix="/urls/restore",
    tags=["URL Restore"]
)

# Authentication
app.include_router(
    signup_router,
    prefix="/auth",
    tags=["Authentication"]
)

app.include_router(
    signin_router,
    prefix="/auth",
    tags=["Authentication"]
)

app.include_router(
    refresh_router,
    prefix="/auth",
    tags=["Authentication"]
)

app.include_router(
    logout_router,
    prefix="/auth",
    tags=["Authentication"]
)

app.include_router(
    password_reset_router,
    prefix="/auth",
    tags=["Authentication"]
)


# Workspaces
app.include_router(workspace_router, tags=["Workspaces"])
app.include_router(workspace_members_router, tags=["Workspaces"])
app.include_router(workspace_update_router, tags=["Workspaces"])
app.include_router(workspace_get_router, tags=["Workspaces"])
app.include_router(workspace_delete_router, tags=["Workspaces"])


# URL sharing
app.include_router(
    share_router,
    prefix="/urls",
    tags=["URL Sharing"]
)


# Users
app.include_router(
    user_create_router,
    prefix="/users",
    tags=["Users"]
)

app.include_router(
    user_get_router,
    prefix="/users",
    tags=["Users"]
)

app.include_router(
    user_update_router,
    prefix="/users",
    tags=["Users"]
)


# Tenants
app.include_router(
    tenant_get_router,
    prefix="/tenants",
    tags=["Tenants"]
)

app.include_router(
    tenant_delete_router,
    prefix="/tenants",
    tags=["Tenants"]
)


# URL operations
app.include_router(
    create.router,
    prefix="/urls",
    tags=["URLs"]
)

app.include_router(
    get.router,
    prefix="/urls",
    tags=["URLs"]
)

app.include_router(
    update.router,
    prefix="/urls",
    tags=["URLs"]
)

app.include_router(
    delete.router,
    prefix="/urls",
    tags=["URLs"]
)

app.include_router(
    redirect.router,
    tags=["Redirect"]
)


# Analytics
app.include_router(
    analytics_router,
    prefix="/analytics",
    tags=["Analytics"]
)


@app.get("/", tags=["Health"])
def root():
    """Return a basic API process response; this does not probe dependencies."""
    return {
        "message": "SNIP API is running"
    }


@app.get("/health", tags=["Health"])
def health_check():
    """Return process liveness only, not database or broker readiness."""
    return {
        "status": "healthy"
    }


@app.get("/auth/me", tags=["Authentication"])
def get_me(current_user: User = Depends(get_current_user)):
    """Return the authenticated user's current database-backed identity fields."""
    return {
        "id": current_user.id,
        "name": current_user.name,
        "email": current_user.email,
        "role": current_user.role.value,
        "tenant_id": current_user.tenant_id
    }
