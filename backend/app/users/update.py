"""Admin-only user activation endpoint with refresh-session revocation."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.permissions import require_admin
from app.database import get_db
from app.models import AuthSession, User, UserRole
from app.users.userschema import UserStatusUpdate

router = APIRouter()


@router.patch("/{user_id}/status")
def update_user_status(
	user_id: int,
	data: UserStatusUpdate,
	admin: User = Depends(require_admin),
	db: Session = Depends(get_db),
):
	"""Change one tenant user's active flag and revoke refresh sessions on disable."""
	user = db.query(User).filter(
		User.id == user_id,
		User.tenant_id == admin.tenant_id,
	).first()

	if not user:
		raise HTTPException(status_code=404, detail="User not found")

	if not data.is_active:
		if user.id == admin.id:
			raise HTTPException(status_code=400, detail="You cannot deactivate your own account")
		if user.role == UserRole.admin:
			active_admin_count = db.query(User).filter(
				User.tenant_id == admin.tenant_id,
				User.role == UserRole.admin,
				User.is_active.is_(True),
			).count()
			if active_admin_count <= 1:
				raise HTTPException(status_code=409, detail="The last active admin cannot be deactivated")

		revoked_at = datetime.now(timezone.utc).replace(tzinfo=None)
		db.query(AuthSession).filter(
			AuthSession.user_id == user.id,
			AuthSession.revoked_at.is_(None),
		).update({"revoked_at": revoked_at}, synchronize_session=False)

	user.is_active = data.is_active
	db.commit()

	return {
		"id": user.id,
		"is_active": user.is_active,
	}
