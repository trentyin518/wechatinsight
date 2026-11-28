"""Collection failover: a data-source rejection/outage retries the job on qovia."""

from __future__ import annotations

import asyncio

from app.core.errors import DataSourceUnavailable
from app.db.models import JobStatus, JobType, Priority
from app.providers.base import ProviderAccount, ProviderArticle, ProviderMetrics
from app.repositories import accounts as accounts_repo
from app.repositories import articles as articles_repo
from app.repositories import jobs as jobs_repo
from worker import engine


class _FailingProvider:
    name = "xmedi"
    supports_metrics = True

    async def get_article_metrics(self, url):
        raise DataSourceUnavailable()

    async def get_articles(self, provider_id, **kwargs):
        raise DataSourceUnavailable()

    async def get_account(self, provider_id):
        raise DataSourceUnavailable()


class _OkProvider:
    name = "qovia"
    supports_metrics = True

    async def get_article_metrics(self, url):
        return ProviderMetrics(provider="qovia", read_count=100, like_count=5)

    async def get_articles(self, provider_id, **kwargs):
        from app.providers.base import ArticlePage

        return ArticlePage(items=[])

    async def get_account(self, provider_id):
        return ProviderAccount(provider="qovia", provider_account_id="qovia-1", name="示例")


def test_metrics_job_fails_over_to_qovia(session, monkeypatch):
    acc = accounts_repo.upsert_from_provider(
        session, ProviderAccount(provider="xmedi", provider_account_id="xm-1", name="示例")
    )
    article = articles_repo.upsert_from_provider(
        session,
        acc.id,
        ProviderArticle(
            provider="xmedi", title="文章", url="https://mp.weixin.qq.com/s/abc"
        ),
    )
    job = jobs_repo.create_job(
        session,
        job_type=JobType.SYNC_METRICS,
        target_type="article",
        target_id=article.id,
        provider="xmedi",
        priority=Priority.B,
    )
    session.commit()
    # The engine claims (start) a job before running it, moving PENDING -> RUNNING.
    assert jobs_repo.start(session, job) is True
    session.commit()

    failing, ok = _FailingProvider(), _OkProvider()
    monkeypatch.setattr(
        engine, "get_provider", lambda name=None: ok if name == "qovia" else failing
    )

    asyncio.run(engine.run_job(session, job))
    session.commit()

    # The failing xmedi attempt was retried on qovia and the job succeeded.
    assert job.status == JobStatus.SUCCESS
    # The account is switched to qovia so later cycles stop hitting xmedi.
    assert acc.primary_provider == "qovia"
