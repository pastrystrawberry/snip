from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Tenant
from app.tenants.tenantsschema import TenantResponse

router = APIRouter()


@router.get("/", response_model=TenantResponse)
def get_current_tenant(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    return db.query(Tenant).filter(
        Tenant.id == current_user.tenant_id
    ).first()
