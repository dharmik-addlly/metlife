"""Read controlled source-category reference values."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from model.api.v1.source import SourceCategoryResponse
from model.database.v1 import SourceCategory


class SourceCategoryService:
    @staticmethod
    async def list_active(
        session: AsyncSession,
    ) -> list[SourceCategoryResponse]:
        statement = (
            select(SourceCategory)
            .where(SourceCategory.active.is_(True))
            .order_by(SourceCategory.label, SourceCategory.category_key)
        )
        categories = (await session.scalars(statement)).all()
        return [
            SourceCategoryResponse.model_validate(category)
            for category in categories
        ]
