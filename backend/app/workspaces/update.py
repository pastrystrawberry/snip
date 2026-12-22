"""Update workspace metadata for an authorized same-tenant admin/coordinator."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Workspace, User
from app.dependencies import require_workspace_creator
from app.workspaces.workspaceschema import WorkspaceCreateRequest

router = APIRouter()


@router.put("/workspaces/{workspace_id}")
def update_workspace(
    workspace_id: int,
    data: WorkspaceCreateRequest,
    current_user: User = Depends(require_workspace_creator),
    db: Session = Depends(get_db)
):
    """Update workspace metadata only after creator-role and tenant-scoped lookup."""
    workspace = db.query(Workspace).filter(
        Workspace.id == workspace_id,
        Workspace.tenant_id == current_user.tenant_id
    ).first()

    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found"
        )

    workspace.name = data.name
    workspace.description = data.description

    db.commit()
    db.refresh(workspace)

    return workspace