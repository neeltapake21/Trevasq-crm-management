import json
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from backend.app.core.database import get_db
from backend.app.core.security import hash_password, normalize_email
from backend.app.models.entities import AdminUser, Role, ActivityLog
from backend.app.schemas import UserResponse, UserCreate, UserPermissionUpdate
from backend.app.api.deps import require_super_admin, EMPLOYEE_ROLES, is_super_admin

router = APIRouter(prefix="/users", tags=["Employees & RBAC Management (Super Admin)"])


@router.get("", response_model=List[UserResponse])
def list_users(
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_super_admin),
):
    """List all company employee accounts and email permissions. Super Admin only."""
    return db.query(AdminUser).order_by(AdminUser.created_at.desc()).all()


@router.get("/roles")
def list_roles_and_permissions(
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_super_admin),
):
    """Return available roles and permission codes configured in RBAC tables. Super Admin only."""
    roles = db.query(Role).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "display_name": r.display_name,
            "description": r.description,
            "permissions": [rp.permission.code for rp in r.role_permissions if rp.permission],
        }
        for r in roles
    ]


@router.post("", response_model=UserResponse)
def create_user(
    user_in: UserCreate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_super_admin),
):
    """Create a new TrevasQ employee account with default email sending access."""
    email = normalize_email(user_in.email)
    existing = db.query(AdminUser).filter(AdminUser.email == email).first()
    if existing:
        raise HTTPException(status_code=400, detail="User with this email already exists")

    if user_in.role not in EMPLOYEE_ROLES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid role specified. Allowed roles: {', '.join(sorted(EMPLOYEE_ROLES))}",
        )

    analytics_scope = user_in.analytics_scope if user_in.analytics_scope in ("own", "team", "company") else "own"
    user = AdminUser(
        name=user_in.name,
        email=email,
        password_hash=hash_password(user_in.password),
        role=user_in.role,
        can_send_emails=user_in.can_send_emails,
        analytics_scope=analytics_scope,
        department=user_in.department,
        project_scope=user_in.project_scope,
        is_active=True,
    )
    db.add(user)
    db.flush()
    db.add(ActivityLog(
        actor_id=current_user.id,
        actor_email=current_user.email,
        action="create_employee",
        entity_type="admin_user",
        entity_id=str(user.id),
        metadata_json=json.dumps({
            "target_email": user.email,
            "role": user.role,
            "can_send_emails": user.can_send_emails,
        }),
    ))
    db.commit()
    db.refresh(user)
    return user


@router.patch("/{user_id}/permissions", response_model=UserResponse)
def update_user_permissions(
    user_id: int,
    payload: UserPermissionUpdate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_super_admin),
):
    """Grant/revoke employee email sending privileges, change roles, or deactivate account."""
    user = db.query(AdminUser).filter(AdminUser.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Employee not found")

    if user.id == current_user.id and payload.is_active is False:
        raise HTTPException(status_code=400, detail="Cannot deactivate your own Super Admin account")
    if user.id == current_user.id and payload.role is not None and payload.role not in ("super_admin", "admin"):
        raise HTTPException(status_code=400, detail="Cannot downgrade your own Super Admin role")

    changes = {}
    if payload.role is not None:
        if payload.role not in EMPLOYEE_ROLES:
            raise HTTPException(status_code=400, detail="Invalid role specified")
        user.role = payload.role
        changes["role"] = payload.role
    if payload.can_send_emails is not None:
        user.can_send_emails = payload.can_send_emails
        changes["can_send_emails"] = payload.can_send_emails
    if payload.analytics_scope is not None:
        if payload.analytics_scope not in ("own", "team", "company"):
            raise HTTPException(status_code=400, detail="analytics_scope must be own, team, or company")
        user.analytics_scope = payload.analytics_scope
        changes["analytics_scope"] = payload.analytics_scope
    if payload.department is not None:
        user.department = payload.department
        changes["department"] = payload.department
    if payload.project_scope is not None:
        user.project_scope = payload.project_scope
        changes["project_scope"] = payload.project_scope
    if payload.is_active is not None:
        user.is_active = payload.is_active
        changes["is_active"] = payload.is_active

    # Super Admin always retains sending privilege unless deactivated
    if is_super_admin(user):
        user.can_send_emails = True
        user.analytics_scope = "company"

    db.add(ActivityLog(
        actor_id=current_user.id,
        actor_email=current_user.email,
        action="update_employee_permissions",
        entity_type="admin_user",
        entity_id=str(user.id),
        metadata_json=json.dumps({"target_email": user.email, "changes": changes}),
    ))
    db.commit()
    db.refresh(user)
    return user
