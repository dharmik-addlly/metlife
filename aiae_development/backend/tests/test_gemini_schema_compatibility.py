"""A compact provider grammar must never weaken application output limits."""

import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

from google.genai.errors import ClientError
from pydantic import BaseModel, Field

from config.v1.metiq_config import GeminiConfig
from core.v1.integrations.gemini.provider import GeminiAIProvider
from core.v1.integrations.gemini.schema_compatibility import compact_schema
from tests import test_gemini_provider as provider_fixture
from tests.test_gemini_provider import (
    FakeClient,
    FakeClientFactory,
    FakeResponse,
)
from utils.v1.errors import ProviderUnavailableError


class Bounded(BaseModel):
    values: list[int] = Field(max_length=1)
    name: str = Field(max_length=3)


class GeminiSchemaCompatibilityTests(unittest.IsolatedAsyncioTestCase):
    def test_schema_keywords_used_as_property_names_or_examples_are_preserved(self):
        class NamedBounds(BaseModel):
            maxLength: str = Field(max_length=3)
            example: dict = Field(default={"maxItems": 2})

        props = compact_schema(NamedBounds)["properties"]
        self.assertIn("maxLength", props)
        self.assertNotIn("maxLength", props["maxLength"])
        self.assertEqual(props["example"]["default"], {"maxItems": 2})

    async def exercise(self, payload):
        models = SimpleNamespace(
            generate_content=AsyncMock(return_value=FakeResponse(parsed=payload))
        )
        provider = GeminiAIProvider(
            GeminiConfig(_env_file=None, GEMINI_ENABLED=True),
            client_factory=FakeClientFactory(FakeClient(models)),
        )
        try:
            result = await provider.generate(
                replace(
                    provider_fixture.GeminiProviderTests.request(),
                    sources=(),
                    response_schema=Bounded,
                )
            )
            self.assertEqual(models.generate_content.await_count, 1)
            schema = models.generate_content.await_args.kwargs["config"].response_schema
            self.assertIsInstance(schema, dict)
            return result
        finally:
            await provider.aclose()

    async def test_complexity_fallback_retains_original_validation(self):
        schema = compact_schema(Bounded)
        self.assertNotIn("maxItems", schema["properties"]["values"])
        self.assertEqual(
            Bounded.model_json_schema()["properties"]["values"]["maxItems"], 1
        )
        result = await self.exercise({"values": [1], "name": "ok"})
        self.assertIsInstance(result.output, Bounded)

    async def test_oversized_values_and_strings_still_fail_closed(self):
        for payload in (
            {"values": [1, 2], "name": "ok"},
            {"values": [1], "name": "too long"},
        ):
            with (
                self.subTest(payload=payload),
                self.assertRaises(ProviderUnavailableError),
            ):
                await self.exercise(payload)

    async def test_unrelated_bad_request_does_not_trigger_a_schema_retry(self):
        models = SimpleNamespace(
            generate_content=AsyncMock(
                side_effect=ClientError(400, {"error": {"message": "Invalid argument"}})
            )
        )
        provider = GeminiAIProvider(
            GeminiConfig(_env_file=None, GEMINI_ENABLED=True),
            client_factory=FakeClientFactory(FakeClient(models)),
        )
        try:
            with self.assertRaises(ProviderUnavailableError):
                await provider.generate(
                    replace(
                        provider_fixture.GeminiProviderTests.request(),
                        sources=(),
                        response_schema=Bounded,
                    )
                )
            self.assertEqual(models.generate_content.await_count, 1)
        finally:
            await provider.aclose()
