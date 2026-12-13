from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Workspace
from app.core.permissions import require_workspace_creator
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
    workspace = Workspace(
        tenant_id=current_user.tenant_id,
        name=data.name,
        description=data.description
    )

    db.add(workspace)
    db.commit()
    db.refresh(workspace)

    return workspace