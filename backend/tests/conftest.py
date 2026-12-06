"""Pytest fixtures: isolated SQLite DB, sessions and a TestClient."""

from __future__ import annotations

import os
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

# Make backend and repo-root packages importable before app modules load.
BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
for path in (str(BACKEND_DIR), str(REPO_ROOT)):
    if path not in sys.path:
        sys.path.insert(0, path)

# Point the app at a throwaway SQLite file *before* importing app modules.
_DB_FILE = Path(tempfile.gettempdir()) / "wechat_insight_pytest.db"
os.environ.setdefault("APP_ENV", "test")
os.environ["DATABASE_URL"] = f"sqlite+pysqlite:///{_DB_FILE}"
os.environ.setdefault("DEFAULT_PROVIDER", "mock")
# Tests must never hit real vendors (a dev .env may hold real keys), so pin the
# failover chain to mock regardless of any ambient PROVIDER_ORDER / .env.
os.environ["PROVIDER_ORDER"] = "mock"
os.environ.setdefault("ALLOW_COLD_START_SEARCH", "true")
os.environ.setdefault("UPLOAD_DIR", str(Path(tempfile.gettempdir()) / "wechat_insight_uploads"))
# The developer's local .env may enable the gray-rollout flags (AUTH_ENFORCED,
# WECHAT_MOCK_ENABLED, admin bootstrap). Tests must be deterministic and start
# from the public/no-auth baseline, so force these off regardless of ambient env.
# (`.env` is loaded later with override=False, so these values win.)
os.environ["AUTH_ENFORCED"] = "false"
os.environ["WECHAT_MOCK_ENABLED"] = "false"
os.environ["WECHAT_APP_ID"] = ""
os.environ["WECHAT_APP_SECRET"] = ""
os.environ["ADMIN_PHONE"] = ""
os.environ["ADMIN_PASSWORD"] = ""
os.environ["ONBOARDING_PROOF_REQUIRED"] = "false"
# Disable the in-process search-retry loop during tests (run it explicitly).
os.environ["SEARCH_RETRY_INTERVAL_SECONDS"] = "0"
os.environ["SEARCH_RETRY_ENABLED"] = "false"
# Collection is OFF by default in production-ish runtime; enable it here so the
# worker tests can exercise the (demand-gated) collection mechanics directly.
os.environ["COLLECTION_ENABLED"] = "true"
# V1.1：生产默认关闭「按需补数据 / 实时内容搜索」（不自动依赖第三方）。测试里显式打开，
# 以覆盖这些（当前用 mock provider 的）代码路径，保持既有用例确定性。
os.environ["ON_DEMAND_SYNC_ENABLED"] = "true"
os.environ["CONTENT_SEARCH_LIVE_ENABLED"] = "true"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import models  # noqa: E402,F401
from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services.ratelimit import rate_limiter  # noqa: E402


@pytest.fixture(autouse=True)
def clean_db() -> Iterator[None]:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    rate_limiter.reset()
    from app.services import accounts as _accounts_service

    _accounts_service.reset_account_search_breaker()
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def session() -> Iterator:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c
