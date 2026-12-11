from sqlalchemy.orm import Session
from backend.app.core.database import engine, Base
from backend.app.core.migrations import ensure_schema_columns, seed_rbac_tables
from backend.app.core.security import hash_password
from backend.app.models.entities import AdminUser, Product


def seed_database(db: Session):
    """Ensure required system baseline (admin accounts and product catalog) exists.
    Never seeds synthetic contacts, leads, inquiries, campaigns, or subscribers.
    """
    Base.metadata.create_all(bind=engine)
    ensure_schema_columns(engine)
    seed_rbac_tables(db)

    # 1. Seed System Admin Users (required for RBAC authentication)
    admin_exists = db.query(AdminUser).filter(AdminUser.email == "admin@trevasq.com").first()
    if not admin_exists:
        users = [
            AdminUser(
                name="TrevasQ System Admin",
                email="admin@trevasq.com",
                password_hash=hash_password("TrevasQ@2026"),
                role="admin",
                is_active=True,
            ),
            AdminUser(
                name="Marketing Manager",
                email="marketing@trevasq.com",
                password_hash=hash_password("TrevasQ@2026"),
                role="marketing_manager",
                is_active=True,
            ),
            AdminUser(
                name="Data Analyst",
                email="analyst@trevasq.com",
                password_hash=hash_password("TrevasQ@2026"),
                role="analyst",
                is_active=True,
            ),
        ]
        db.add_all(users)
        db.commit()

    # 2. Seed Core Product Catalog
    initial_products = [
        ("QGuard", "qguard", "Quantum-resistant endpoint and perimeter security defense platform."),
        ("Quantum Cybersecurity", "quantum-cybersecurity", "Next-generation cryptographic security architecture for enterprise infrastructures."),
        ("Quantum Readiness Assessment", "quantum-readiness-assessment", "Comprehensive algorithmic audit and vulnerability scan for post-quantum transition."),
        ("Quantum Digital Signature", "quantum-digital-signature", "NIST-aligned lattice-based digital signatures guaranteeing long-term document authenticity."),
        ("Quantum Encryption", "quantum-encryption", "Symmetric and asymmetric post-quantum end-to-end data transmission encryption."),
        ("Quantum Hash", "quantum-hash", "Collision-resistant quantum-secure cryptographic hashing protocols."),
    ]

    for name, slug, desc in initial_products:
        p = db.query(Product).filter(Product.slug == slug).first()
        if not p:
            p = Product(name=name, slug=slug, description=desc, status="active")
            db.add(p)
            db.commit()
