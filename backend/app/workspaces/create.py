"""Create a tenant-owned workspace and its creator's initial membership."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Workspace, WorkspaceMember
from app.dependencies import require_workspace_creator
from app.workspaces.workspaceschema import (
    WorkspaceCreateRequest,
    WorkspaceResponse
)

router = APIRouter()


@router.post(
    "/workspaces",
    response_model=WorkspaceResponse,
    status_code=status.HTTP_201_CREATED
)
def create_workspace(
    data: WorkspaceCreateRequest,
    current_user=Depends(require_workspace_creator),
    db: Session = Depends(get_db)
):
    """Create a tenant-owned workspace and make its creator the first member."""
    workspace = Workspace(
        tenant_id=current_user.tenant_id,
        name=data.name,
        description=data.description
    )

    db.add(workspace)
    db.flush()

    membership = WorkspaceMember(
        tenant_id=current_user.tenant_id,
        workspace_id=workspace.id,
        user_id=current_user.id,
        added_by=current_user.id
    )
    db.add(membership)
    db.commit()
    db.refresh(workspace)

    return workspace