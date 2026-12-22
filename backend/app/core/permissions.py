
"""Reusable role gates layered on top of current-user authentication."""

from fastapi import Depends, HTTPException, status

from app.models import User, UserRole
from app.dependencies import get_current_user


def require_admin(
    current_user: User = Depends(get_current_user)
):
    """Enforce the administrator boundary after shared token authentication."""
    if current_user.role != UserRole.admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )

    return current_user


def require_coordinator(
    current_user: User = Depends(get_current_user)
):
    """Allow coordinator-level reads while keeping admin-only actions separate."""
    if current_user.role not in (
        UserRole.coordinator,
        UserRole.admin
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Coordinator or Admin access required"
        )

    return current_user
