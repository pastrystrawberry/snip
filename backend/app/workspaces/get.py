from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Workspace, User

router = APIRouter()


@router.get("/workspaces")
def get_workspaces(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    workspaces = db.query(Workspace).filter(
        Workspace.tenant_id == current_user.tenant_id
    ).all()

    return workspaces