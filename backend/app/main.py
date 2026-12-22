
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware
from fastapi import Depends
from app.dependencies import get_current_user
from app.models import User
import asyncio
from contextlib import asynccontextmanager
from app.reports.routes import router as reports_router
from app.urls.share import router as share_router
from app.messaging.publisher import flush_local_buffer
from app.messaging.connection import close_connection
# Load environment variables before accessing them
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from app.auth.signup import router as signup_router
from app.auth.signin import router as signin_router
from app.auth.refresh import router as refresh_router
from app.auth.logout import router as logout_router
from app.auth.password_reset import router as password_reset_router
from app.workspaces.create import router as workspace_router
from app.workspaces.delete import router as workspace_delete_router
from app.workspaces.get import router as workspace_get_router
from app.workspaces.members import router as workspace_members_router
from app.workspaces.update import router as workspace_update_router
from app.users.create import router as user_create_router
from app.users.get import router as user_get_router
from app.urls import create, get, update, delete, redirect
from app.analytics.clicks import router as analytics_router
from app.tenants.get import router as tenant_get_router
from app.tenants.delete import router as tenant_delete_router
from app.core.storage import create_bucket
from app.invitations.routes import router as invitation_router


@asynccontextmanager
async def lifespan(app: FastAPI):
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
from app.auth.google import router as google_router

app.include_router(google_router)
# Required for Authlib OAuth state management
session_secret = os.getenv("SESSION_SECRET_KEY")

if not session_secret:
    raise RuntimeError("SESSION_SECRET_KEY is missing")


app.add_middleware(
    SessionMiddleware,
    secret_key=session_secret,
    same_site="lax",
    https_only=os.getenv("ENVIRONMENT") == "production"
)
app.include_router(
    reports_router,
    prefix="/reports",
    tags=["Reports"]
)
app.include_router(
    invitation_router,
    prefix="/invitations",
    tags=["Invitations"]
)
# Authentication routes
app.include_router(
    signup_router,
    prefix="/auth",
    tags=["Authentication"]
)
app.include_router(workspace_router, tags=["Workspaces"])



app.include_router(workspace_members_router, tags=["Workspaces"])

app.include_router(workspace_update_router, tags=["Workspaces"])
app.include_router(workspace_get_router, tags=["Workspaces"])
app.include_router(workspace_delete_router, tags=["Workspaces"])

app.include_router(
    share_router,
    prefix="/urls",
    tags=["URL Sharing"]
)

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
    tenant_get_router,
    prefix="/tenants",
    tags=["Tenants"]
)
app.include_router(
    tenant_delete_router,
    prefix="/tenants",
    tags=["Tenants"]
)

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

app.include_router(
    analytics_router,
    prefix="/analytics",
    tags=["Analytics"]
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

from app.auth import password_reset

app.include_router(password_reset.router)

@app.get("/", tags=["Health"])
def root():
    return {
        "message": "SNIP API is running"
    }


@app.get("/health", tags=["Health"])
def health_check():
    return {
        "status": "healthy"
    }
@app.get("/auth/me", tags=["Authentication"])
def get_me(current_user: User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "name": current_user.name,
        "email": current_user.email,
        "role": current_user.role.value,
        "tenant_id": current_user.tenant_id
    }