from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, declarative_base

from app.config import settings

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}

engine = create_engine(settings.database_url, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def ensure_schema():
    Base.metadata.create_all(bind=engine)
    user_columns = {column["name"] for column in inspect(engine).get_columns("users")}
    if "full_name" not in user_columns:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE users ADD COLUMN full_name VARCHAR"))

    seed_admin()


def seed_admin():
    """Create (or refresh) the admin account from ADMIN_EMAIL / ADMIN_PASSWORD."""
    if not (settings.admin_identity and settings.admin_password):
        return
    from app import auth
    from app.models import User

    with SessionLocal() as session:
        admin = session.query(User).filter(User.email == settings.admin_identity).first()
        if admin is None:
            session.add(User(
                email=settings.admin_identity,
                full_name="Administrator",
                hashed_password=auth.hash_password(settings.admin_password),
            ))
        elif not auth.verify_password(settings.admin_password, admin.hashed_password):
            admin.hashed_password = auth.hash_password(settings.admin_password)
        session.commit()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
