import unittest
from uuid import uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from config.v1.database import get_db
from core.v1.services.foundation_seed_service import FoundationSeedService
from core.v1.services.source.source_category_seed_service import (
    CANONICAL_SOURCE_CATEGORIES,
    SourceCategorySeedService,
)
from core.v1.services.source.source_category_service import SourceCategoryService
from model.database.v1 import SourceCategory
from tests.foundation_fakes import FoundationDatabaseTestCase


class SourceCategorySeedTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()

    async def asyncTearDown(self) -> None:
        await self.close_foundation_database()

    async def test_seed_creates_exact_canonical_categories(self) -> None:
        count = await SourceCategorySeedService.seed(self.session)

        categories = list(
            (
                await self.session.scalars(
                    select(SourceCategory).order_by(SourceCategory.category_key)
                )
            ).all()
        )
        expected = sorted(
            CANONICAL_SOURCE_CATEGORIES,
            key=lambda category: category["category_key"],
        )

        self.assertEqual(count, 8)
        self.assertEqual(len(categories), 8)
        self.assertEqual(
            [category.category_key for category in categories],
            [category["category_key"] for category in expected],
        )
        for actual, reference in zip(categories, expected, strict=True):
            self.assertEqual(actual.label, reference["label"])
            self.assertEqual(actual.description, reference["description"])
            self.assertEqual(
                actual.allowed_extensions,
                list(reference["allowed_extensions"]),
            )
            self.assertEqual(actual.extraction_strategy, "deferred")
            self.assertTrue(actual.requires_human_review)
            self.assertTrue(actual.active)

    async def test_seed_is_idempotent_and_updates_known_reference_values(self) -> None:
        await SourceCategorySeedService.seed(self.session)
        category = await self.session.scalar(
            select(SourceCategory).where(
                SourceCategory.category_key == "business_requirements"
            )
        )
        assert category is not None
        original_id = category.id
        category.label = "Outdated label"
        category.allowed_extensions = [".invalid"]
        category.active = False
        await self.session.commit()

        count = await SourceCategorySeedService.seed(self.session)
        refreshed = await self.session.scalar(
            select(SourceCategory).where(
                SourceCategory.category_key == "business_requirements"
            )
        )

        self.assertEqual(count, 8)
        self.assertIsNotNone(refreshed)
        assert refreshed is not None
        self.assertEqual(refreshed.id, original_id)
        self.assertEqual(refreshed.label, "Business requirements")
        self.assertEqual(
            refreshed.allowed_extensions,
            [".pdf", ".docx", ".txt", ".md"],
        )
        self.assertTrue(refreshed.active)

    async def test_seed_keeps_unknown_custom_categories(self) -> None:
        custom_id = uuid4()
        self.session.add(
            SourceCategory(
                id=custom_id,
                category_key="local_market_note",
                label="Local market note",
                description="A locally managed source category.",
                allowed_extensions=[".txt"],
                extraction_strategy="manual",
                requires_human_review=False,
                active=False,
            )
        )
        await self.session.commit()

        await SourceCategorySeedService.seed(self.session)
        custom = await self.session.get(SourceCategory, custom_id)

        self.assertIsNotNone(custom)
        assert custom is not None
        self.assertEqual(custom.label, "Local market note")
        self.assertEqual(custom.extraction_strategy, "manual")
        self.assertFalse(custom.requires_human_review)
        self.assertFalse(custom.active)


class SourceCategoryServiceTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        await SourceCategorySeedService.seed(self.session)

    async def asyncTearDown(self) -> None:
        await self.close_foundation_database()

    async def test_list_active_excludes_inactive_categories_and_orders_by_label(
        self,
    ) -> None:
        category = await self.session.scalar(
            select(SourceCategory).where(
                SourceCategory.category_key == "questionnaire"
            )
        )
        assert category is not None
        category.active = False
        await self.session.commit()

        categories = await SourceCategoryService.list_active(self.session)

        labels = [item.label for item in categories]
        self.assertEqual(labels, sorted(labels))
        self.assertNotIn("Questionnaire", labels)
        self.assertEqual(len(categories), 7)


class SourceCategoryRouteTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        await FoundationSeedService.seed(self.session, self.foundation_config)
        await SourceCategorySeedService.seed(self.session)
        from core.v1.services.auth import AuthService

        self.principal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)

    async def asyncTearDown(self) -> None:
        await self.close_foundation_database()

    async def test_source_category_route_returns_standard_contract(self) -> None:
        from core.v1.api.source.source_category_api import router
        from core.v1.services.auth import get_current_principal

        app = FastAPI()
        app.include_router(router, prefix="/api/v1/source-categories")
        app.dependency_overrides[get_db] = self.database_override
        app.dependency_overrides[get_current_principal] = lambda: self.principal

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get("/api/v1/source-categories")

        body = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(body["success"], True)
        self.assertEqual(body["message"], "Source categories loaded.")
        self.assertEqual(body["status_code"], 200)
        self.assertEqual(len(body["data"]), 8)
        self.assertEqual(
            [item["label"] for item in body["data"]],
            sorted(item["label"] for item in body["data"]),
        )
