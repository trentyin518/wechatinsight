"""wechat_accounts: inferred category/region flags

Neither xmedi nor qovia provide 所属行业(category) / 运营地区(region), so we infer
them from the search keyword and flag them as inferred.

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-29

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("wechat_accounts") as batch:
        batch.add_column(
            sa.Column(
                "category_inferred",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            )
        )
        batch.add_column(
            sa.Column(
                "region_inferred",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("wechat_accounts") as batch:
        batch.drop_column("region_inferred")
        batch.drop_column("category_inferred")
