"""Admin endpoint that deactivates the current tenant without deleting its data."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.permissions import require_admin
from app.database import get_db
from app.models import Tenant, User


router = APIRouter()


@router.delete("/", status_code=status.HTTP_200_OK)
def deactivate_current_tenant(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Disable the current tenant without deleting its users or business data."""
    tenant = db.query(Tenant).filter(
        Tenant.id == current_user.tenant_id
    ).first()

    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tenant not found"
        )

    tenant.is_active = False
    db.commit()

    return {"message": "Tenant deactivated successfully"}
