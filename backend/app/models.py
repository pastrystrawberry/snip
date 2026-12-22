
"""SQLAlchemy persistence model for tenant, workspace, URL, identity, and job data.

Composite tenant foreign keys on memberships and URLs enforce ownership pairs in
PostgreSQL as well as in route queries. Relationship cascades here apply to ORM
operations; they should not be confused with database-level ON DELETE actions.
"""

from datetime import datetime
import enum

from sqlalchemy import (
    BigInteger,
    String,
    Text,
    Boolean,
    Integer,
    DateTime,
    TIMESTAMP,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    UniqueConstraint,
    CHAR,
    func,
)
from sqlalchemy import Column, BigInteger, ForeignKey, String, DateTime
from sqlalchemy.orm import relationship
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


# ==========================================
# ENUMS
# ==========================================

class UserRole(enum.Enum):
    """Application role values used by route authorization checks."""
    admin = "admin"
    coordinator = "coordinator"
    member = "member"
    viewer = "viewer"


# ==========================================
# TENANT MODEL
# ==========================================

class Tenant(Base):
    """Top-level company boundary owning users, workspaces, links, and audit data."""
    __tablename__ = "tenants"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    company_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    domain_name: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        server_default=func.now()
    )

    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        server_default=func.now(),
        onupdate=func.now()
    )

    users = relationship(
        "User",
        back_populates="tenant"
    )

    urls = relationship(
        "URL",
        back_populates="tenant"
    )

    audit_logs = relationship(
        "AuditLog",
        back_populates="tenant"
    )
    workspaces = relationship(
    "Workspace",
    back_populates="tenant"
    )


# ==========================================
# USER MODEL
# ==========================================

class User(Base):
    """Tenant identity with local credentials, role, activity, and workspace relations."""
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tenants.id"),
        nullable=False
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    email: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=True
    )
    must_change_password: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False
    )

    password_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True
    )

    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole),
        default=UserRole.member,
        nullable=False
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        server_default=func.now()
    )

    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        server_default=func.now(),
        onupdate=func.now()
    )

    __table_args__ = (
        UniqueConstraint(
            "id",
            "tenant_id",
            name="uq_user_id_tenant"
        ),
    )
    workspace_members = relationship(
    "WorkspaceMember",
    foreign_keys="[WorkspaceMember.user_id, WorkspaceMember.tenant_id]",
    back_populates="user"
    )
    tenant = relationship(
        "Tenant",
        back_populates="users"
    )

    urls = relationship(
        "URL",
        back_populates="user",
        foreign_keys="URL.user_id, URL.tenant_id"
    )

    auth_sessions = relationship(
        "AuthSession",
        back_populates="user"
    )

    security = relationship(
        "UserSecurity",
        back_populates="user",
        uselist=False
    )
    oauth_accounts = relationship(
        "OAuthAccount",
        back_populates="user",
        cascade="all, delete-orphan"
    )

# ==========================================
# URL MODEL
# ==========================================

class URL(Base):
    """Short-link resource whose composite FKs bind creator and workspace to one tenant."""
    __tablename__ = "urls"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    uid: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False
    )

    original_url: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False
    )

    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tenants.id"),
        nullable=False
    )

    is_custom_alias: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False
    )

    clicks_count: Mapped[int] = mapped_column(
        BigInteger,
        default=0,
        nullable=False
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    deletion_token: Mapped[str | None] = mapped_column(
        String(36),
        nullable=True,
        unique=True
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        server_default=func.now()
    )

    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        server_default=func.now(),
        onupdate=func.now()
    )
    workspace_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False
    )
    rate_limit_en: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False
    )
    max_requests: Mapped[int] = mapped_column(
        Integer,
        default=10,
        nullable=False
    )
    rate_limit_window: Mapped[int] = mapped_column(
        Integer,
        default=60,
        nullable=False
    )

    __table_args__ = (
    ForeignKeyConstraint(
        ["user_id", "tenant_id"],
        ["users.id", "users.tenant_id"],
        name="fk_url_user_tenant"
    ),

    ForeignKeyConstraint(
        ["workspace_id", "tenant_id"],
        ["workspaces.id", "workspaces.tenant_id"],
        name="fk_url_workspace_tenant"
    ),
    )

    user = relationship(
        "User",
        back_populates="urls",
        foreign_keys=[user_id, tenant_id]
    )

    tenant = relationship(
        "Tenant",
        back_populates="urls",
        foreign_keys=[tenant_id]
    )

    clicks = relationship(
        "URLClick",
        back_populates="url"
    )
    workspace = relationship(
    "Workspace",
    back_populates="urls",
    foreign_keys=[workspace_id, tenant_id]
    )
    
# ==========================================
# URL CLICK MODEL
# ==========================================

class URLClick(Base):
    """Append-style redirect telemetry; unique event_id makes consumer replay idempotent."""
    __tablename__ = "url_clicks"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )
    event_id: Mapped[str | None] = mapped_column(
        String(26),
        unique=True,
        nullable=True
    )

    url_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("urls.id"),
        nullable=False
    )

    clicked_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        server_default=func.now()
    )

    referrer: Mapped[str | None] = mapped_column(
        String(2048),
        nullable=True
    )

    user_agent: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True
    )

    country_code: Mapped[str | None] = mapped_column(
        CHAR(2),
        nullable=True
    )
    

    url = relationship(
        "URL",
        back_populates="clicks"
    )


# ==========================================
# AUTH SESSION MODEL
# ==========================================

class AuthSession(Base):
    """Persist hashed refresh credentials and one-time OAuth handoffs with expiry/revocation."""
    __tablename__ = "auth_sessions"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id"),
        nullable=False
    )

    refresh_token_hash: Mapped[str] = mapped_column(
        CHAR(64),
        nullable=False
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False
    )

    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        server_default=func.now()
    )

    user = relationship(
        "User",
        back_populates="auth_sessions"
    )


# ==========================================
# USER SECURITY MODEL
# ==========================================

class UserSecurity(Base):
    """Reserved per-user security settings; current routes do not implement 2FA."""
    __tablename__ = "user_security"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id"),
        unique=True,
        nullable=False
    )

    totp_secret_encrypted: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True
    )

    is_2fa_enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        server_default=func.now()
    )

    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        server_default=func.now(),
        onupdate=func.now()
    )

    user = relationship(
        "User",
        back_populates="security"
    )


# ==========================================
# AUDIT LOG MODEL
# ==========================================

class AuditLog(Base):
    """Tenant-associated action record with optional actor and event deduplication key."""
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tenants.id"),
        nullable=False
    )
    event_id: Mapped[str | None] = mapped_column(
    String(26),
    unique=True,
    nullable=True
    )
    actor_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("users.id"),
        nullable=True
    )

    action: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    target_type: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True
    )

    target_id: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    ip_address: Mapped[str | None] = mapped_column(
        String(45),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        server_default=func.now()
    )

    tenant = relationship(
        "Tenant",
        back_populates="audit_logs"
    )

    actor = relationship(
        "User",
        foreign_keys=[actor_user_id]
    )
    
class OAuthAccount(Base):
    """Link a provider subject to one local user without treating provider roles as SNIP roles."""
    __tablename__ = "oauth_accounts"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False
    )

    provider: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    provider_user_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    email: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint(
            "provider",
            "provider_user_id",
            name="uq_oauth_provider_user"
        ),
    )

    user = relationship("User", back_populates="oauth_accounts")
class Invitation(Base):
    """Store a hashed, expiring invite token; acceptance is not currently routed."""
    __tablename__ = "invitations"

    id = mapped_column(BigInteger, primary_key=True)
    tenant_id = mapped_column(
        BigInteger,
        ForeignKey("tenants.id"),
        nullable=False
    )
    email = mapped_column(String(255), nullable=False)
    role = mapped_column(Enum(UserRole), nullable=False)
    token_hash = mapped_column(CHAR(64), unique=True, nullable=False)
    expires_at = mapped_column(DateTime, nullable=False)
    accepted_at = mapped_column(DateTime, nullable=True)
    created_by = mapped_column(
        BigInteger,
        ForeignKey("users.id"),
        nullable=False
    )
    created_at = mapped_column(
        TIMESTAMP,
        server_default=func.now()
    )
class PasswordResetCode(Base):
    """Store only reset-token digests plus expiry and one-time-use state."""
    __tablename__ = "password_reset_codes"

    id = Column(BigInteger, primary_key=True, index=True)

    user_id = Column(
        BigInteger,
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    code_hash = Column(String(64), nullable=False, unique=True)

    expires_at = Column(
        DateTime(timezone=True),
        nullable=False
    )

    used_at = Column(
        DateTime(timezone=True),
        nullable=True
    )

    user = relationship("User")

# ==========================================
# WORKSPACE MODEL
# ==========================================

class Workspace(Base):
    """Tenant-owned container for workspace membership and URLs."""
    __tablename__ = "workspaces"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tenants.id"),
        nullable=False
    )

    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    is_archived: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        server_default=func.now()
    )

    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        server_default=func.now(),
        onupdate=func.now()
    )

    __table_args__ = (
        UniqueConstraint(
            "id",
            "tenant_id",
            name="uq_workspace_id_tenant"
        ),
    )
    tenant = relationship(
        "Tenant",
        back_populates="workspaces"
    )

    members = relationship(
    "WorkspaceMember",
    back_populates="workspace",
    cascade="all, delete-orphan",
    foreign_keys="[WorkspaceMember.workspace_id, WorkspaceMember.tenant_id]"
    )

    urls = relationship(
    "URL",
    back_populates="workspace",
    cascade="all, delete-orphan",
    foreign_keys="[URL.workspace_id, URL.tenant_id]"
    )
# ==========================================
# WORKSPACE MEMBER MODEL
# ==========================================

class WorkspaceMember(Base):
    """Many-to-many access edge whose composite FKs enforce tenant consistency."""
    __tablename__ = "workspace_members"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False
    )

    workspace_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False
    )

    added_by: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        server_default=func.now(),
        nullable=False
    )

    __table_args__ = (
        # Workspace must belong to the same tenant
        ForeignKeyConstraint(
            ["workspace_id", "tenant_id"],
            ["workspaces.id", "workspaces.tenant_id"],
            name="fk_workspace_member_workspace"
        ),

        # User must belong to the same tenant
        ForeignKeyConstraint(
            ["user_id", "tenant_id"],
            ["users.id", "users.tenant_id"],
            name="fk_workspace_member_user"
        ),

        # The person adding the member must belong to the same tenant
        ForeignKeyConstraint(
            ["added_by", "tenant_id"],
            ["users.id", "users.tenant_id"],
            name="fk_workspace_member_added_by"
        ),

        # A user cannot be added to the same workspace twice
        UniqueConstraint(
            "workspace_id",
            "user_id",
            name="uq_workspace_member"
        ),
    )

    workspace = relationship(
        "Workspace",
        back_populates="members",
        foreign_keys=[workspace_id, tenant_id]
    )

    user = relationship(
        "User",
        back_populates="workspace_members",
        foreign_keys=[user_id, tenant_id]
    )
# ==========================================
# REPORT MODEL
# ==========================================

class ReportStatus(enum.Enum):
    """Persisted report worker lifecycle values."""
    queued = "queued"
    running = "running"
    ready = "ready"
    failed = "failed"


class Report(Base):
    """Async report job state, requester/tenant scope, and private object location."""
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tenants.id"),
        nullable=False,
        index=True
    )

    requested_by: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id"),
        nullable=False
    )

    status: Mapped[ReportStatus] = mapped_column(
        Enum(ReportStatus),
        default=ReportStatus.queued,
        nullable=False
    )

    file_path: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True
    )

    download_token_hash: Mapped[str | None] = mapped_column(
        CHAR(64),
        unique=True,
        nullable=True
    )

    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )
    attempt_count: Mapped[int] = mapped_column(
    Integer,
    default=0,
    server_default="0",
    nullable=False
    )
class Notification(Base):
    """Recipient-specific share notification keyed by publisher event ID."""
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    event_id: Mapped[str] = mapped_column(
        String(26),
        unique=True,
        nullable=False
    )

    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tenants.id"),
        nullable=False
    )

    recipient_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id"),
        nullable=False
    )

    actor_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id"),
        nullable=False
    )

    url_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("urls.id"),
        nullable=False
    )

    message: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    is_read: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        server_default=func.now(),
        nullable=False
    )