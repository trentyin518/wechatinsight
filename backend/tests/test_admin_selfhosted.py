"""Admin self-hosted ingestion endpoints: operator CSV import + quality report."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.db.models import OnboardingStatus, User
from app.main import app
from app.security import passwords

ADMIN_PHONE = "13700137003"
ADMIN_PASSWORD = "admin1234"

CSV = (
    "account_source_id,article_id,observed_at,authorization_id,"
    "account_name,title,article_url,published_at,reads,likes,watching\n"
    "acc-1,art-1,2026-12-01T10:00:00Z,auth-1,测试号,标题,"
    "https://mp.weixin.qq.com/s/abc,2026-12-01T09:00:00Z,12000,320,180\n"
)


def _add_admin(session) -> None:
    session.add(
        User(
            phone=ADMIN_PHONE,
            password_hash=passwords.hash_password(ADMIN_PASSWORD),
            display_name="运营",
            is_admin=True,
            onboarding_status=OnboardingStatus.APPROVED,
        )
    )
    session.commit()


def _login(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/auth/login", json={"phone": ADMIN_PHONE, "password": ADMIN_PASSWORD}
    )
    assert resp.status_code == 200, resp.text


def test_operator_import_persists_and_is_idempotent(session):
    _add_admin(session)
    with TestClient(app) as admin_client:
        _login(admin_client)

        first = admin_client.post("/api/v1/admin/import/operator", json={"csv": CSV})
        assert first.status_code == 200, first.text
        body = first.json()
        assert body["rows"] == 1
        assert body["errors"] == []
        assert body["persisted"]["created_accounts"] == 1
        assert body["persisted"]["created_articles"] == 1

        # Re-importing the same file must not duplicate accounts/articles/snapshots.
        second = admin_client.post("/api/v1/admin/import/operator", json={"csv": CSV})
        assert second.status_code == 200, second.text
        persisted = second.json()["persisted"]
        assert persisted["created_accounts"] == 0
        assert persisted["reused_accounts"] == 1
        assert persisted["skipped_snapshots"] >= 1

        report = admin_client.get("/api/v1/admin/quality-report")
        assert report.status_code == 200, report.text
        summary = report.json()
        assert summary["accounts"] == 1
        assert summary["metric_snapshots"] >= 1
        assert "authorizations_by_status" in summary


def test_operator_import_rejects_bad_header(session):
    _add_admin(session)
    with TestClient(app) as admin_client:
        _login(admin_client)
        resp = admin_client.post(
            "/api/v1/admin/import/operator", json={"csv": "foo,bar\n1,2\n"}
        )
        assert resp.status_code == 400


def test_selfhosted_admin_requires_admin(client):
    assert client.post("/api/v1/admin/import/operator", json={"csv": CSV}).status_code in (401, 403)
    assert client.get("/api/v1/admin/quality-report").status_code in (401, 403)
