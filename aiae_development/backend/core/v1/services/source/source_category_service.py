"""Read controlled source-category reference values.

The service returns active source categories in their controlled display order. It
provides intake clients with valid classification choices without exposing database
records directly.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from model.api.v1.source import SourceCategoryResponse
from model.database.v1 import SourceCategory


class SourceCategoryService:
    """Coordinate source category business operations."""

    @staticmethod
    async def list_active(
        session: AsyncSession,
    ) -> list[SourceCategoryResponse]:
        """Return the visible active collection."""
        statement = (
            select(SourceCategory)
            .where(SourceCategory.active.is_(True))
            .order_by(SourceCategory.label, SourceCategory.category_key)
        )
        categories = (await session.scalars(statement)).all()
        return [
            SourceCategoryResponse.model_validate(category) for category in categories
        ]
