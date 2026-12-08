"""
Copyright 2026 Inmanta
Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at
    http://www.apache.org/licenses/LICENSE-2.0
Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
Contact: code@inmanta.com
"""

import datetime
import uuid
from collections.abc import Sequence

from inmanta.db.models import Token
from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession


class TokenRepository:
    """
    Data access for the token registry. Holds the SQLAlchemy statements for the token table and runs them
    against a caller-provided session. The caller owns the transaction and commits at the operation boundary;
    these methods never commit.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_jti(self, jti: uuid.UUID) -> Token | None:
        """Return the registry entry for the given jti, or None if there is none."""
        result = await self.session.execute(select(Token).where(Token.jti == jti))
        return result.scalar_one_or_none()

    async def list_for_environment(self, environment: uuid.UUID) -> Sequence[Token]:
        """Return the registered tokens scoped to the given environment, newest first."""
        result = await self.session.execute(
            select(Token).where(Token.environment == environment).order_by(Token.issued_at.desc())
        )
        return result.scalars().all()

    async def add(self, token: Token) -> None:
        """Stage a new token for insertion and flush it so a bad value surfaces here. The caller commits."""
        self.session.add(token)
        await self.session.flush()

    async def revoke(self, jti: uuid.UUID, environment: uuid.UUID) -> bool:
        """
        Revoke the token with the given jti within the given environment. Returns whether a matching token
        existed (so the caller can distinguish a real revoke from an unknown jti). Revoking is idempotent:
        revoking an already-revoked token keeps its original revocation time. The caller commits.
        """
        result = await self.session.execute(
            update(Token)
            .where(Token.jti == jti, Token.environment == environment)
            .values(revoked_at=func.coalesce(Token.revoked_at, func.now()))
            .returning(Token.jti)
        )
        return result.first() is not None

    async def mark_used(self, jti: uuid.UUID, when: datetime.datetime) -> None:
        """Record that the token with the given jti was just used to authenticate. The caller commits."""
        await self.session.execute(update(Token).where(Token.jti == jti).values(last_used=when))

    async def delete_stale(self, cutoff: datetime.datetime) -> None:
        """
        Delete registry entries that stopped being useful before the given cutoff: tokens that expired, and
        tokens that were revoked, before that moment. Both are kept until then for auditing. The caller
        commits.
        """
        await self.session.execute(
            delete(Token).where(
                or_(
                    and_(Token.expires_at.is_not(None), Token.expires_at < cutoff),
                    and_(Token.revoked_at.is_not(None), Token.revoked_at < cutoff),
                )
            )
        )
