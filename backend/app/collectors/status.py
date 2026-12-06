"""指标状态常量与判定（V1.1 §3.7）。

`0` 代表确实为零，``None`` 代表没有可用值，二者不得混用；区间值使用 ``censored``。
"""
from __future__ import annotations

EXACT = "exact"
CENSORED = "censored"
MISSING = "missing"
UNSUPPORTED = "unsupported"
UNAUTHORIZED = "unauthorized"
STALE = "stale"
INVALID = "invalid"

VALID_STATUSES: frozenset[str] = frozenset(
    {EXACT, CENSORED, MISSING, UNSUPPORTED, UNAUTHORIZED, STALE, INVALID}
)


def status_of(value: int | float | None) -> str:
    """精确值 -> exact；缺失 -> missing。"""
    return EXACT if value is not None else MISSING
