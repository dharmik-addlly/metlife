"""Seed the controlled source-category reference values.

This service inserts or updates the controlled source-category definitions required by
intake. Repeated seeding keeps stable keys while bringing labels and ordering to the
configured baseline.
"""

from typing import Final, TypedDict

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from model.database.v1 import SourceCategory


class SourceCategoryDefinition(TypedDict):
    """Define the data and behavior for source category definition."""

    category_key: str
    label: str
    description: str
    allowed_extensions: tuple[str, ...]
    requires_human_review: bool
    active: bool


CANONICAL_SOURCE_CATEGORIES: Final[tuple[SourceCategoryDefinition, ...]] = (
    {
        "category_key": "business_requirements",
        "label": "Business requirements",
        "description": "Business requirement documents and requirement notes.",
        "allowed_extensions": (
            ".pdf",
            ".docx",
            ".txt",
            ".md",
            ".html",
            ".htm",
        ),
        "requires_human_review": True,
        "active": True,
    },
    {
        "category_key": "business_rules",
        "label": "Business rules",
        "description": (
            "Policies, decision tables, and rules that govern the application."
        ),
        "allowed_extensions": (
            ".pdf",
            ".docx",
            ".txt",
            ".md",
            ".xlsx",
            ".xls",
            ".csv",
            ".json",
        ),
        "requires_human_review": True,
        "active": True,
    },
    {
        "category_key": "questionnaire",
        "label": "Questionnaire",
        "description": (
            "Discovery questions used to clarify business and technical needs."
        ),
        "allowed_extensions": (".xlsx", ".xls", ".csv", ".docx", ".pdf"),
        "requires_human_review": True,
        "active": True,
    },
    {
        "category_key": "response_sheet",
        "label": "Response sheet",
        "description": "Completed answers received from business or technical teams.",
        "allowed_extensions": (".xlsx", ".xls", ".csv"),
        "requires_human_review": True,
        "active": True,
    },
    {
        "category_key": "data_sample",
        "label": "Data sample",
        "description": (
            "Sample records used to understand fields, formats, and data quality."
        ),
        "allowed_extensions": (".xlsx", ".xls", ".csv", ".json"),
        "requires_human_review": True,
        "active": True,
    },
    {
        "category_key": "meeting_transcript",
        "label": "Meeting transcript",
        "description": (
            "Meeting notes or transcripts that capture decisions and clarifications."
        ),
        "allowed_extensions": (".txt", ".md", ".docx", ".pdf", ".vtt", ".srt"),
        "requires_human_review": True,
        "active": True,
    },
    {
        "category_key": "architecture_document",
        "label": "Architecture document",
        "description": "Architecture diagrams and technical design documents.",
        "allowed_extensions": (".pdf", ".docx", ".pptx", ".vsdx"),
        "requires_human_review": True,
        "active": True,
    },
    {
        "category_key": "data_mapping",
        "label": "Data mapping",
        "description": "Mappings between source fields and the target data model.",
        "allowed_extensions": (".xlsx", ".xls", ".csv", ".json", ".pdf"),
        "requires_human_review": True,
        "active": True,
    },
    {
        "category_key": "general_document",
        "label": "General document",
        "description": (
            "Supporting project material that does not fit another category."
        ),
        "allowed_extensions": (
            ".pdf",
            ".docx",
            ".xlsx",
            ".xls",
            ".csv",
            ".txt",
            ".md",
            ".html",
            ".htm",
        ),
        "requires_human_review": True,
        "active": True,
    },
)


class SourceCategorySeedService:
    """Coordinate source category seed business operations."""

    @staticmethod
    async def seed(session: AsyncSession) -> int:
        """Create required source category seed records when they are missing."""
        rows = [
            {
                **definition,
                "allowed_extensions": list(definition["allowed_extensions"]),
            }
            for definition in CANONICAL_SOURCE_CATEGORIES
        ]
        statement = insert(SourceCategory).values(rows)
        statement = statement.on_conflict_do_update(
            index_elements=[SourceCategory.category_key],
            set_={
                "label": statement.excluded.label,
                "description": statement.excluded.description,
                "allowed_extensions": statement.excluded.allowed_extensions,
                "requires_human_review": statement.excluded.requires_human_review,
                "active": statement.excluded.active,
            },
        )
        try:
            await session.execute(statement)
            await session.commit()
            session.expire_all()
            return len(CANONICAL_SOURCE_CATEGORIES)
        except BaseException:
            await session.rollback()
            raise
