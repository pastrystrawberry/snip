"""List workspaces visible to the authenticated tenant user and their role."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Workspace, WorkspaceMember, User, UserRole

router = APIRouter()


@router.get("/workspaces")
def get_workspaces(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """List tenant workspaces, restricting ordinary users to their memberships."""
    query = db.query(Workspace).filter(
        Workspace.tenant_id == current_user.tenant_id
    )

    if current_user.role not in (UserRole.admin, UserRole.coordinator):
        member_workspaces = db.query(
            WorkspaceMember.workspace_id
        ).filter(
            WorkspaceMember.user_id == current_user.id,
            WorkspaceMember.tenant_id == current_user.tenant_id
        )
        query = query.filter(Workspace.id.in_(member_workspaces))

    return query.order_by(Workspace.name).all()