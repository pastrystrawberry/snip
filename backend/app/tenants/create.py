"""Create tenant rows inside a caller-owned registration transaction."""

from sqlalchemy.orm import Session

from app.models import Tenant


def create_tenant(
    company_name: str,
    domain_name: str,
    db: Session
) -> Tenant:
    """Stage a tenant row in the caller's transaction; the caller commits it."""
    existing_tenant = db.query(Tenant).filter(
        Tenant.domain_name == domain_name
    ).first()

    if existing_tenant:
        raise ValueError("Company already exists")

    tenant = Tenant(
        company_name=company_name,
        domain_name=domain_name,
        is_active=True
    )
    db.add(tenant)
    db.flush()

    return tenant
