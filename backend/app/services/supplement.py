"""Backfill account profile fields the primary provider omits.

Xmedi's WeChat search/profile returns only ``account_id + name`` (no avatar,
subject, industry, region or description), so those columns stay ``None``. Qovia
exposes them. This module looks the *same* official account up on a secondary
provider (default ``qovia``) and fills only the blank fields — never overwriting
data the primary provider already returned.
"""

from __future__ import annotations

import asyncio
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import ProviderAccountMapping, WechatAccount
from app.providers.base import ProviderAccount, WeChatProvider
from app.providers.registry import configured_providers, get_provider

logger = logging.getLogger("wechat_insight.supplement")

SECONDARY_PROVIDER = "qovia"

# Profile fields we backfill only when the primary source left them empty.
_PROFILE_FIELDS = (
    "wechat_id",
    "avatar_url",
    "verification_subject",
    "category",
    "region",
    "description",
)

# Avoid paying for the same lookup on every search once we've tried an account
# in this process and found nothing (resets on restart, which is fine).
_ATTEMPTED: set[int] = set()


def _is_blank(value: object) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def needs_supplement(account: WechatAccount) -> bool:
    return any(_is_blank(getattr(account, field, None)) for field in _PROFILE_FIELDS)


def _fill_missing(account: WechatAccount, candidate: ProviderAccount) -> bool:
    changed = False
    for field in _PROFILE_FIELDS:
        if _is_blank(getattr(account, field, None)) and not _is_blank(
            getattr(candidate, field, None)
        ):
            setattr(account, field, getattr(candidate, field))
            changed = True
    return changed


def _ensure_mapping(
    session: Session, account: WechatAccount, provider: str, provider_account_id: str
) -> None:
    exists = session.scalar(
        select(ProviderAccountMapping).where(
            ProviderAccountMapping.provider == provider,
            ProviderAccountMapping.provider_account_id == provider_account_id,
        )
    )
    if exists is None:
        session.add(
            ProviderAccountMapping(
                account_id=account.id,
                provider=provider,
                provider_account_id=provider_account_id,
            )
        )


async def _find_on_secondary(
    provider: WeChatProvider, account: WechatAccount
) -> ProviderAccount | None:
    """Locate the same official account on the secondary provider.

    Matches by ``wechat_id`` first (precise), then by exact display name.
    """
    keywords: list[str] = []
    for key in (account.wechat_id, account.name):
        if key and key.strip() and key not in keywords:
            keywords.append(key)

    for keyword in keywords:
        try:
            page = await provider.search_accounts(keyword, page=1, page_size=10)
        except Exception:  # a secondary lookup must never break the primary flow
            logger.warning("supplement lookup failed for %r", keyword, exc_info=True)
            continue
        if account.wechat_id:
            for cand in page.items:
                if cand.wechat_id == account.wechat_id:
                    return cand
        for cand in page.items:
            if cand.name == account.name:
                return cand
    return None


def _resolve_secondary(name: str) -> WeChatProvider | None:
    try:
        settings = get_settings()
    except Exception:
        return None
    if name not in configured_providers(settings):
        return None
    try:
        return get_provider(name)
    except Exception:
        logger.warning("cannot resolve secondary provider %r", name, exc_info=True)
        return None


async def resolve_secondary_id(
    session: Session, account: WechatAccount, *, secondary: str = SECONDARY_PROVIDER
) -> str | None:
    """Return the secondary provider's account id for ``account``.

    Reuses an existing mapping, else looks the account up on the secondary and
    stores the mapping. Used by collection failover.
    """
    if account.primary_provider == secondary:
        return None
    existing = session.scalar(
        select(ProviderAccountMapping).where(
            ProviderAccountMapping.account_id == account.id,
            ProviderAccountMapping.provider == secondary,
        )
    )
    if existing is not None:
        return existing.provider_account_id
    provider = _resolve_secondary(secondary)
    if provider is None:
        return None
    candidate = await _find_on_secondary(provider, account)
    if candidate is None or not candidate.provider_account_id:
        return None
    _ensure_mapping(session, account, secondary, candidate.provider_account_id)
    session.flush()
    return candidate.provider_account_id


async def supplement_account(
    session: Session, account: WechatAccount, *, secondary: str = SECONDARY_PROVIDER
) -> bool:
    """Backfill blank profile fields on ``account`` from ``secondary``.

    Returns True when at least one field was filled. Also records the secondary
    mapping so the same lookup can be reused later.
    """
    if account.primary_provider == secondary or not needs_supplement(account):
        return False
    provider = _resolve_secondary(secondary)
    if provider is None:
        return False
    candidate = await _find_on_secondary(provider, account)
    if candidate is None or not candidate.provider_account_id:
        return False
    _ensure_mapping(session, account, secondary, candidate.provider_account_id)
    filled = _fill_missing(account, candidate)
    if filled:
        session.flush()
    return filled


async def supplement_many(
    session: Session,
    accounts: list[WechatAccount],
    *,
    primary: str | None = None,
    secondary: str = SECONDARY_PROVIDER,
    limit: int = 6,
) -> int:
    """Best-effort backfill for a page of search results.

    Bounded (``limit``) and sequential to keep the request session safe and search
    latency predictable. Failures never propagate to the caller.
    """
    if primary == secondary:
        return 0
    if _resolve_secondary(secondary) is None:
        return 0

    targets = [
        acc
        for acc in accounts
        if needs_supplement(acc) and acc.id not in _ATTEMPTED
    ][:limit]

    filled_count = 0
    for acc in targets:
        _ATTEMPTED.add(acc.id)
        try:
            if await supplement_account(session, acc, secondary=secondary):
                filled_count += 1
        except Exception:  # never let supplementation fail the search
            logger.warning("supplement failed for account %s", acc.id, exc_info=True)
    return filled_count
