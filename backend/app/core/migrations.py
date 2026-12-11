from sqlalchemy import text, inspect
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from backend.app.models.entities import Role, Permission, RolePermission

# Idempotent column additions for existing databases
COLUMN_MIGRATIONS = [
    ("admin_users", "can_send_emails", "BOOLEAN NOT NULL DEFAULT 1"),
    ("admin_users", "analytics_scope", "VARCHAR(30) NOT NULL DEFAULT 'own'"),
    ("admin_users", "department", "VARCHAR(100)"),
    ("admin_users", "project_scope", "VARCHAR(150)"),
    ("campaigns", "created_by_id", "INTEGER"),
    ("campaigns", "updated_by_id", "INTEGER"),
    ("campaigns", "sent_by_id", "INTEGER"),
    ("newsletter_subscribers", "category", "VARCHAR(100) NOT NULL DEFAULT 'general'"),
    ("newsletter_campaigns", "approval_status", "VARCHAR(50) NOT NULL DEFAULT 'approved'"),
    ("newsletter_campaigns", "updated_by_id", "INTEGER"),
    ("newsletter_campaigns", "approved_by_id", "INTEGER"),
    ("newsletter_campaigns", "sent_by_id", "INTEGER"),
    ("newsletter_campaigns", "event_id", "INTEGER"),
    ("prospect_targeted_emails", "created_by_id", "INTEGER"),
    ("prospect_targeted_emails", "sent_by_id", "INTEGER"),
]

ROLE_DEFINITIONS = [
    ("super_admin", "Super Admin", "Full platform control including API keys, SMTP, integrations, security, and employee RBAC."),
    ("admin", "Administrator (Legacy Super Admin)", "Backwards-compatible Super Admin alias with full infrastructure and user management control."),
    ("hr", "HR", "Human resources & recruitment outreach, full email automation privileges."),
    ("team_lead", "Team Lead", "Team campaign coordination, review/approval, and full email automation privileges."),
    ("project_lead", "Project Lead", "Project outreach and announcements, full email automation privileges."),
    ("executive", "Executive / Employee", "Company employee with email campaign creation, AI drafting, scheduling, and sending privileges."),
    ("marketing_manager", "Marketing Manager", "Marketing campaign execution, templates, and product/newsletter communication."),
    ("analyst", "Analyst", "Analytics & authorized company employee email campaign execution."),
]

PERMISSION_CODES = [
    ("email.dashboard", "Open email automation dashboards"),
    ("email.create", "Create email campaigns and drafts"),
    ("email.ai_generate", "Generate email drafts using backend AI service"),
    ("email.send", "Send and schedule authorized campaigns through central email service"),
    ("email.view_own", "View own campaign history and execution results"),
    ("email.view_company_analytics", "View company-wide analytics across all employees"),
    ("events.manage", "Create CRM events and draft event-triggered newsletters"),
    ("events.approve", "Approve event-triggered newsletter distribution"),
    ("infra.credentials", "View and modify SMTP/ESP API keys and webhook secrets"),
    ("infra.settings", "Modify global sending limits and provider integrations"),
    ("users.manage", "Create, edit, deactivate employees and revoke email permissions"),
]

ROLE_PERMISSION_MAP = {
    "super_admin": [c for c, _ in PERMISSION_CODES],
    "admin": [c for c, _ in PERMISSION_CODES],
    "hr": ["email.dashboard", "email.create", "email.ai_generate", "email.send", "email.view_own", "events.manage"],
    "team_lead": ["email.dashboard", "email.create", "email.ai_generate", "email.send", "email.view_own", "email.view_company_analytics", "events.manage", "events.approve"],
    "project_lead": ["email.dashboard", "email.create", "email.ai_generate", "email.send", "email.view_own", "events.manage"],
    "marketing_manager": ["email.dashboard", "email.create", "email.ai_generate", "email.send", "email.view_own", "email.view_company_analytics", "events.manage", "events.approve"],
    "executive": ["email.dashboard", "email.create", "email.ai_generate", "email.send", "email.view_own", "events.manage"],
    "analyst": ["email.dashboard", "email.create", "email.ai_generate", "email.send", "email.view_own", "email.view_company_analytics"],
}


def ensure_schema_columns(engine: Engine) -> None:
    """Safely add new columns to pre-existing database tables if missing."""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        for table_name, col_name, col_type in COLUMN_MIGRATIONS:
            if table_name not in existing_tables:
                continue
            existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
            if col_name not in existing_cols:
                conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type}"))


def seed_rbac_tables(db: Session) -> None:
    """Populate normalized roles, permissions, and role_permissions tables idempotently."""
    role_objs = {}
    for name, display_name, desc in ROLE_DEFINITIONS:
        role = db.query(Role).filter(Role.name == name).first()
        if not role:
            role = Role(name=name, display_name=display_name, description=desc)
            db.add(role)
            db.flush()
        role_objs[name] = role

    perm_objs = {}
    for code, desc in PERMISSION_CODES:
        perm = db.query(Permission).filter(Permission.code == code).first()
        if not perm:
            perm = Permission(code=code, description=desc)
            db.add(perm)
            db.flush()
        perm_objs[code] = perm

    for role_name, perm_codes in ROLE_PERMISSION_MAP.items():
        role = role_objs[role_name]
        for code in perm_codes:
            perm = perm_objs[code]
            exists = db.query(RolePermission).filter(
                RolePermission.role_id == role.id,
                RolePermission.permission_id == perm.id,
            ).first()
            if not exists:
                db.add(RolePermission(role_id=role.id, permission_id=perm.id))
    db.commit()
