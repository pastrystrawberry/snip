"""Read and mutate workspace membership with tenant-aware authorization checks."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Workspace, WorkspaceMember, User, UserRole
from app.dependencies import get_current_user, require_workspace_creator

router = APIRouter()


@router.get("/workspaces/{workspace_id}/members")
def get_workspace_members(
    workspace_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """List members after checking tenant ownership and workspace visibility."""
    workspace = db.query(Workspace).filter(
        Workspace.id == workspace_id,
        Workspace.tenant_id == current_user.tenant_id
    ).first()

    if not workspace:
        raise HTTPException(status_code=404, detail="Workspace not found")

    has_access = db.query(WorkspaceMember.id).filter(
        WorkspaceMember.workspace_id == workspace_id,
        WorkspaceMember.user_id == current_user.id,
        WorkspaceMember.tenant_id == current_user.tenant_id
    ).first()

    if not has_access and current_user.role not in (
        UserRole.admin,
        UserRole.coordinator
    ):
        raise HTTPException(status_code=403, detail="No workspace access")

    members = db.query(User).join(
        WorkspaceMember,
        (WorkspaceMember.user_id == User.id)
        & (WorkspaceMember.tenant_id == User.tenant_id)
    ).filter(
        WorkspaceMember.workspace_id == workspace_id,
        WorkspaceMember.tenant_id == current_user.tenant_id,
        User.tenant_id == current_user.tenant_id
    ).order_by(User.name).all()

    return [
        {
            "id": member.id,
            "name": member.name,
            "email": member.email,
            "role": member.role.value,
            "is_active": member.is_active
        }
        for member in members
    ]


# ADD MEMBER
@router.post(
    "/workspaces/{workspace_id}/members",
    status_code=status.HTTP_201_CREATED
)
def add_workspace_member(
    workspace_id: int,
    user_id: int,
    current_user: User = Depends(require_workspace_creator),
    db: Session = Depends(get_db)
):
    """Add a same-tenant user using the composite tenant/workspace constraints."""
    workspace = db.query(Workspace).filter(
        Workspace.id == workspace_id,
        Workspace.tenant_id == current_user.tenant_id
    ).first()

    if not workspace:
        raise HTTPException(
            status_code=404,
            detail="Workspace not found"
        )

    user = db.query(User).filter(
        User.id == user_id,
        User.tenant_id == current_user.tenant_id
    ).first()

    if not user:
        raise HTTPException(
            status_code=404,
            detail="User not found in your company"
        )

    existing_member = db.query(WorkspaceMember).filter(
        WorkspaceMember.workspace_id == workspace_id,
        WorkspaceMember.user_id == user_id
    ).first()

    if existing_member:
        raise HTTPException(
            status_code=409,
            detail="User is already a workspace member"
        )

    member = WorkspaceMember(
        tenant_id=current_user.tenant_id,
        workspace_id=workspace_id,
        user_id=user_id,
        added_by=current_user.id
    )

    db.add(member)
    db.commit()

    return {"message": "Member added successfully"}


# REMOVE MEMBER
@router.delete(
    "/workspaces/{workspace_id}/members/{user_id}"
)
def remove_workspace_member(
    workspace_id: int,
    user_id: int,
    current_user: User = Depends(require_workspace_creator),
    db: Session = Depends(get_db)
):
    """Remove a membership edge; this does not deactivate the tenant user."""
    member = db.query(WorkspaceMember).filter(
        WorkspaceMember.workspace_id == workspace_id,
        WorkspaceMember.user_id == user_id,
        WorkspaceMember.tenant_id == current_user.tenant_id
    ).first()

    if not member:
        raise HTTPException(
            status_code=404,
            detail="Workspace member not found"
        )

    db.delete(member)
    db.commit()

    return {"message": "Member removed successfully"}