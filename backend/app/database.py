import logging
import time

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import declarative_base
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from typing import AsyncGenerator

from .config import settings

logger = logging.getLogger("videogen.slow_query")

# SQLite（测试 / 本地轻量部署）不接受 pool_size / max_overflow，按方言选择参数
_is_sqlite = settings.DATABASE_URL.startswith("sqlite")
_engine_kwargs = (
    {"pool_pre_ping": True}
    if _is_sqlite
    else {
        "pool_recycle": 3600,
        "pool_pre_ping": True,
        "pool_size": 10,
        "max_overflow": 20,
        # asyncpg 原生服务端参数：单条 SQL 超时，防止慢查询拖垮连接池
        "connect_args": {"server_settings": {"statement_timeout": str(settings.DB_STATEMENT_TIMEOUT_MS)}},
    }
)

engine = create_async_engine(
    settings.DATABASE_URL,
    **_engine_kwargs,
)

@event.listens_for(engine.sync_engine, "before_cursor_execute")
def _before_cursor_execute(conn, cursor, statement, parameters, context, executemany):
    context._videogen_query_start = time.perf_counter()


@event.listens_for(engine.sync_engine, "after_cursor_execute")
def _after_cursor_execute(conn, cursor, statement, parameters, context, executemany):
    start = getattr(context, "_videogen_query_start", None)
    if start is None:
        return
    elapsed_ms = (time.perf_counter() - start) * 1000
    if elapsed_ms >= settings.SLOW_QUERY_THRESHOLD_MS:
        # 只记录 SQL 摘要，不记录参数值，避免泄露密码/令牌等敏感数据
        sql_preview = " ".join(statement.split())[:300]
        logger.warning("Slow query %.1fms: %s", elapsed_ms, sql_preview)


# 创建会话工厂（统一使用 async_sessionmaker）
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

Base = declarative_base()

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session() as session:
        yield session

async def init_db():
    async with engine.begin() as conn:
        if not _is_sqlite:
            # 多 worker 并发启动时串行化 DDL，避免 CREATE TYPE / CREATE TABLE 竞态
            await conn.execute(
                text("SELECT pg_advisory_xact_lock(:lock_key)"),
                {"lock_key": 0x564944454F47454E},
            )
        await conn.run_sync(Base.metadata.create_all)
