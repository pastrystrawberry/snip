from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.core.permissions import require_coordinator
from app.models import User

router = APIRouter()


@router.get("/")
def get_tenant_users(
    current_user: User = Depends(require_coordinator),
    db: Session = Depends(get_db)
):
    users = db.query(User).filter(
        User.tenant_id == current_user.tenant_id
    ).order_by(User.name).all()

    return [
        {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role": user.role.value,
            "is_active": user.is_active
        }
        for user in users
    ]