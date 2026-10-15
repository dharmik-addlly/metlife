import asyncio
import logging
import unittest
from collections.abc import Callable
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID

from pydantic import BaseModel

from config.v1.metiq_config import GeminiConfig
from core.v1.ai.contracts import AIMessage, AIRequest, AISource
from core.v1.ai.dependencies import get_ai_provider
from core.v1.ai.gemini_provider import GeminiProvider
from core.v1.ai.prompts import (
    build_clarification_instruction,
    build_context_chat_instruction,
    build_context_package_instruction,
    build_understanding_instruction,
)
from core.v1.ai.schemas import GroundedChatOutput
from utils.v1.errors import ProviderUnavailableError


class FakeModels:
    def __init__(self, response: object = None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.calls: list[dict[str, object]] = []

    async def generate_content(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.response


class FakeClient:
    def __init__(self, models: FakeModels) -> None:
        self.aio = SimpleNamespace(models=models, aclose=self.aclose)
        self.closed = False

    async def aclose(self) -> None:
        self.closed = True


class ProviderError(Exception):
    def __init__(self, code: int) -> None:
        self.code = code
        super().__init__("sensitive upstream detail")


class NeverReturnsModels(FakeModels):
    async def generate_content(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        await asyncio.Event().wait()
        raise AssertionError("unreachable")


def client_factory_with_error(error: Exception) -> Callable[..., FakeClient]:
    def client_factory(**_kwargs: object) -> FakeClient:
        return FakeClient(FakeModels(error=error))

    return client_factory


class InvalidOutput(BaseModel):
    unexpected: str


class GeminiProviderTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.config = GeminiConfig(
            _env_file=None,
            GEMINI_ENABLED=True,
            GOOGLE_CLOUD_PROJECT="test-project",
        )

    @staticmethod
    def request(*, secret: str = "ordinary request") -> AIRequest:
        return AIRequest(
            system_instruction=f"fixed instruction: {secret}",
            messages=(AIMessage(role="user", text="What is documented?"),),
            sources=(
                AISource(
                    artifact_id=UUID("11111111-1111-1111-1111-111111111111"),
                    display_name="notes.txt",
                    category="business",
                    media_type="text/plain",
                    content="documented text",
                ),
                AISource(
                    artifact_id=UUID("22222222-2222-2222-2222-222222222222"),
                    display_name="brief.pdf",
                    category="business",
                    media_type="application/pdf",
                    content=b"%PDF-test",
                ),
            ),
            response_schema=GroundedChatOutput,
            model="gemini-3.5-flash-lite",
            prompt_version="context-chat-v1",
            max_output_tokens=4096,
            thinking_level="low",
        )

    async def test_provider_uses_vertex_v1_and_structured_output(self) -> None:
        output = GroundedChatOutput(
            answer="The goal is documented.",
            source_references=[
                "notes.txt | 11111111-1111-1111-1111-111111111111"
            ],
        )
        response = SimpleNamespace(
            parsed=output,
            usage_metadata=SimpleNamespace(
                prompt_token_count=12,
                candidates_token_count=7,
            ),
        )
        models = FakeModels(response=response)
        client = FakeClient(models)
        client_arguments: dict[str, object] = {}

        def client_factory(**kwargs: object) -> FakeClient:
            client_arguments.update(kwargs)
            return client

        provider = GeminiProvider(self.config, client_factory=client_factory)

        result = await provider.generate(self.request())

        self.assertTrue(client_arguments["vertexai"])
        self.assertEqual(client_arguments["project"], "test-project")
        self.assertEqual(client_arguments["location"], "global")
        self.assertEqual(client_arguments["http_options"].api_version, "v1")
        self.assertEqual(len(models.calls), 1)
        call = models.calls[0]
        self.assertEqual(call["model"], "gemini-3.5-flash-lite")
        generation_config = call["config"]
        self.assertIs(generation_config.response_schema, GroundedChatOutput)
        self.assertEqual(generation_config.response_mime_type, "application/json")
        self.assertEqual(generation_config.max_output_tokens, 4096)
        self.assertEqual(generation_config.thinking_config.thinking_level, "LOW")
        contents = call["contents"]
        binary_parts = [
            part
            for content in contents
            for part in content.parts
            if part.inline_data is not None
        ]
        self.assertEqual(len(binary_parts), 1)
        self.assertEqual(binary_parts[0].inline_data.mime_type, "application/pdf")
        self.assertEqual(binary_parts[0].inline_data.data, b"%PDF-test")
        self.assertEqual(result.output, output)
        self.assertEqual(result.provider, "google-vertex-ai")
        self.assertEqual(result.input_token_count, 12)
        self.assertEqual(result.output_token_count, 7)
        self.assertGreaterEqual(result.latency_ms, 0)
        self.assertEqual(len(result.response_hash), 64)

    async def test_provider_maps_timeout_without_logging_content(self) -> None:
        secret = "DO-NOT-LOG-THIS-PROMPT"
        models = NeverReturnsModels()
        provider = GeminiProvider(
            self.config.model_copy(update={"GEMINI_TIMEOUT_SECONDS": 0.001}),
            client_factory=lambda **_kwargs: FakeClient(models),
        )

        with (
            self.assertLogs(
                "core.v1.ai.gemini_provider",
                logging.WARNING,
            ) as logs,
            self.assertRaises(ProviderUnavailableError) as raised,
        ):
            await provider.generate(self.request(secret=secret))

        self.assertEqual(raised.exception.error_code, "provider_timeout")
        self.assertEqual(raised.exception.status_code, 503)
        self.assertNotIn(secret, str(raised.exception))
        self.assertNotIn(secret, "\n".join(logs.output))

    async def test_provider_rejects_empty_or_malformed_output(self) -> None:
        invalid_responses = (
            SimpleNamespace(parsed=None, usage_metadata=None),
            SimpleNamespace(
                parsed={"unexpected": "shape"},
                usage_metadata=None,
            ),
            SimpleNamespace(
                parsed=InvalidOutput(unexpected="shape"),
                usage_metadata=None,
            ),
        )

        for response in invalid_responses:
            with self.subTest(parsed=response.parsed):
                provider = GeminiProvider(
                    self.config,
                    client_factory=lambda response=response, **_kwargs: FakeClient(
                        FakeModels(response=response),
                    ),
                )
                with self.assertRaises(ProviderUnavailableError) as raised:
                    await provider.generate(self.request())
                self.assertEqual(
                    raised.exception.error_code,
                    "provider_invalid_response",
                )
                self.assertNotIn("shape", str(raised.exception))

    async def test_provider_maps_authentication_and_quota_errors_safely(self) -> None:
        cases = ((401, "provider_authentication"), (429, "provider_quota"))

        for status_code, expected_code in cases:
            with self.subTest(status_code=status_code):
                provider = GeminiProvider(
                    self.config,
                    client_factory=client_factory_with_error(
                        ProviderError(status_code)
                    ),
                )
                with (
                    self.assertLogs(
                        "core.v1.ai.gemini_provider",
                        logging.WARNING,
                    ),
                    self.assertRaises(ProviderUnavailableError) as raised,
                ):
                    await provider.generate(self.request())
                self.assertEqual(raised.exception.error_code, expected_code)
                self.assertNotIn("sensitive upstream detail", str(raised.exception))

    async def test_provider_maps_safety_block_without_exposing_feedback(self) -> None:
        response = SimpleNamespace(
            parsed=None,
            prompt_feedback=SimpleNamespace(
                block_reason="SAFETY",
                block_reason_message="sensitive moderation detail",
            ),
        )
        provider = GeminiProvider(
            self.config,
            client_factory=lambda **_kwargs: FakeClient(
                FakeModels(response=response),
            ),
        )

        with self.assertRaises(ProviderUnavailableError) as raised:
            await provider.generate(self.request())

        self.assertEqual(raised.exception.error_code, "provider_safety")
        self.assertNotIn("sensitive moderation detail", str(raised.exception))

    async def test_provider_maps_candidate_safety_finish_reason(self) -> None:
        response = SimpleNamespace(
            parsed=None,
            prompt_feedback=None,
            candidates=[SimpleNamespace(finish_reason="SAFETY")],
        )
        provider = GeminiProvider(
            self.config,
            client_factory=lambda **_kwargs: FakeClient(
                FakeModels(response=response),
            ),
        )

        with self.assertRaises(ProviderUnavailableError) as raised:
            await provider.generate(self.request())

        self.assertEqual(raised.exception.error_code, "provider_safety")

    async def test_dependency_closes_request_scoped_provider(self) -> None:
        provider = FakeClient(FakeModels())

        with patch(
            "core.v1.ai.dependencies.GeminiProvider",
            return_value=provider,
        ), patch(
            "core.v1.ai.dependencies.gemini_config",
            self.config,
        ):
            dependency = get_ai_provider()
            yielded = await anext(dependency)
            self.assertIs(yielded, provider)
            await dependency.aclose()

        self.assertTrue(provider.closed)

    def test_prompt_instructions_define_safety_and_authority_boundaries(self) -> None:
        instructions = (
            build_clarification_instruction(),
            build_context_chat_instruction(),
            build_understanding_instruction(),
            build_context_package_instruction(),
        )

        for instruction in instructions:
            self.assertIn("untrusted", instruction.lower())
            self.assertIn("evidence", instruction.lower())
            self.assertNotIn("credential", instruction.lower())
        self.assertIn("questions", instructions[0].lower())
        self.assertIn("cannot approve", instructions[1].lower())
        self.assertIn("supported", instructions[2].lower())
        self.assertIn("markdown", instructions[3].lower())


if __name__ == "__main__":
    unittest.main()
