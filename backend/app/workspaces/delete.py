"""Delete a workspace after role and tenant checks; ORM relationships own cleanup."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Workspace, User
from app.dependencies import require_workspace_creator

router = APIRouter()


@router.delete("/workspaces/{workspace_id}")
def delete_workspace(
    workspace_id: int,
    current_user: User = Depends(require_workspace_creator),
    db: Session = Depends(get_db)
):
    """Delete an authorized tenant workspace through SQLAlchemy relationships."""
    workspace = db.query(Workspace).filter(
        Workspace.id == workspace_id,
        Workspace.tenant_id == current_user.tenant_id
    ).first()

    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found"
        )

    db.delete(workspace)
    db.commit()

    return {"message": "Workspace and its associated data deleted successfully"}