"""数据库连接与会话管理。"""

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import DB_FILE

# BackgroundTasks 在独立线程执行，SQLite 需要放开线程检查
engine = create_engine(
    f"sqlite:///{DB_FILE}",
    connect_args={"check_same_thread": False},
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

Base = declarative_base()


def get_db():
    """FastAPI 依赖：每个请求一个会话，请求结束自动关闭，避免连接泄漏。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
