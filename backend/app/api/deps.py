from typing import List, Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from backend.app.core.database import get_db
from backend.app.core.security import decode_access_token
from backend.app.models.entities import AdminUser

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)

def get_current_user(
    db: Session = Depends(get_db),
    token: Optional[str] = Depends(oauth2_scheme)
) -> AdminUser:
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token payload missing user identifier",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = db.query(AdminUser).filter(AdminUser.id == int(user_id)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive user account")
    return user


SUPER_ADMIN_ROLES = {"super_admin", "admin"}
EMPLOYEE_ROLES = {
    "super_admin",
    "admin",
    "hr",
    "team_lead",
    "project_lead",
    "executive",
    "marketing_manager",
    "analyst",
    "employee",
}


def is_super_admin(user: AdminUser) -> bool:
    return bool(user and user.role in SUPER_ADMIN_ROLES)


def require_super_admin(current_user: AdminUser = Depends(get_current_user)) -> AdminUser:
    """Strictly restrict sensitive credentials, infrastructure settings, and RBAC to Super Admin."""
    if not is_super_admin(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Super Admin privileges required."
        )
    return current_user


def require_email_privilege(current_user: AdminUser = Depends(get_current_user)) -> AdminUser:
    """Allow any active authorized TrevasQ employee with can_send_emails=True to use Email Automation."""
    if not current_user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive user account")
    if current_user.role not in EMPLOYEE_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Authorized employee account required."
        )
    if not is_super_admin(current_user) and not getattr(current_user, "can_send_emails", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email sending privileges have been revoked by Super Admin."
        )
    return current_user


def can_view_company_analytics(user: AdminUser) -> bool:
    if is_super_admin(user):
        return True
    if getattr(user, "analytics_scope", "own") in ("company", "team"):
        return True
    return user.role in ("marketing_manager", "team_lead", "analyst")


def require_roles(allowed_roles: List[str]):
    def role_checker(current_user: AdminUser = Depends(get_current_user)) -> AdminUser:
        effective_allowed = set(allowed_roles)
        if "admin" in effective_allowed:
            effective_allowed.add("super_admin")
        if current_user.role not in effective_allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Requires one of roles: {', '.join(allowed_roles)}"
            )
        return current_user
    return role_checker
