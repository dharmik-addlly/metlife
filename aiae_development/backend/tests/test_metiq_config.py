import importlib
import os
import unittest
from unittest.mock import patch

from pydantic import ValidationError


class GeminiConfigTests(unittest.TestCase):
    def test_gemini_config_has_safe_defaults(self) -> None:
        from config.v1.metiq_config import GeminiConfig

        config = GeminiConfig(_env_file=None)

        self.assertFalse(config.GEMINI_ENABLED)
        self.assertIsNone(config.GOOGLE_CLOUD_PROJECT)
        self.assertEqual(config.GOOGLE_CLOUD_LOCATION, "global")
        self.assertIsNone(config.GOOGLE_APPLICATION_CREDENTIALS)
        self.assertEqual(config.GEMINI_MODEL, "gemini-3.6-flash")
        self.assertIsNone(config.GEMINI_REVIEW_MODEL)
        self.assertIsNone(config.GEMINI_BUILD_MODEL)
        self.assertEqual(config.GEMINI_BUILD_MAX_OUTPUT_TOKENS, 65536)
        self.assertEqual(config.GEMINI_MAX_OUTPUT_TOKENS, 4096)
        self.assertNotIn(
            "GEMINI_REQUIREMENTS_MAX_OUTPUT_TOKENS", type(config).model_fields
        )
        self.assertNotIn(
            "GEMINI_TEST_CASES_MAX_OUTPUT_TOKENS", type(config).model_fields
        )
        self.assertEqual(config.GEMINI_THINKING_LEVEL, "medium")
        self.assertEqual(config.GEMINI_REVIEW_THINKING_LEVEL, "high")
        self.assertEqual(
            config.GEMINI_CLARIFICATION_PROMPT_VERSION,
            "clarification-v5",
        )
        self.assertEqual(
            config.GEMINI_CONTEXT_CHAT_PROMPT_VERSION,
            "context-chat-v3",
        )
        self.assertEqual(
            config.GEMINI_UNDERSTANDING_PROMPT_VERSION,
            "understanding-v11",
        )
        self.assertEqual(
            config.GEMINI_CONTEXT_PACKAGE_PROMPT_VERSION,
            "context-package-v10",
        )
        self.assertEqual(config.GEMINI_REQUIREMENTS_PROMPT_VERSION, "requirements-v12")
        self.assertEqual(config.GEMINI_TEST_CASES_PROMPT_VERSION, "test-cases-v12")
        self.assertEqual(config.GEMINI_HISTORY_MESSAGE_LIMIT, 40)
        self.assertEqual(config.GEMINI_MAX_SOURCE_ARTIFACTS, 20)
        self.assertEqual(config.GEMINI_MAX_SOURCE_CHARACTERS, 300_000)
        self.assertEqual(config.GEMINI_EVIDENCE_MAX_CONCURRENCY, 6)
        self.assertNotIn("GEMINI_TIMEOUT_SECONDS", type(config).model_fields)
        self.assertNotIn("GEMINI_MAX_LARGE_SOURCE_ARTIFACTS", type(config).model_fields)
        self.assertNotIn("GEMINI_MAX_CORPUS_CHARACTERS", type(config).model_fields)
        self.assertFalse(config.GEMINI_ALLOW_UNSCANNED_SOURCES_IN_DEVELOPMENT)
        self.assertNotIn("GOOGLE_API_KEY", type(config).model_fields)
        self.assertNotIn("GEMINI_API_KEY", type(config).model_fields)

    def test_unscanned_override_is_development_only(self) -> None:
        from config.v1.metiq_config import GeminiConfig

        development = GeminiConfig(
            _env_file=None,
            APP_ENVIRONMENT="development",
            GEMINI_ALLOW_UNSCANNED_SOURCES_IN_DEVELOPMENT=True,
        )

        self.assertTrue(development.GEMINI_ALLOW_UNSCANNED_SOURCES_IN_DEVELOPMENT)
        with self.assertRaisesRegex(ValidationError, "development"):
            GeminiConfig(
                _env_file=None,
                APP_ENVIRONMENT="production",
                GEMINI_ALLOW_UNSCANNED_SOURCES_IN_DEVELOPMENT=True,
            )

    def test_import_does_not_require_credentials(self) -> None:
        clean_environment = {
            key: value
            for key, value in os.environ.items()
            if key
            not in {
                "GOOGLE_APPLICATION_CREDENTIALS",
                "GOOGLE_API_KEY",
                "GEMINI_API_KEY",
            }
        }

        with patch.dict(os.environ, clean_environment, clear=True):
            module = importlib.import_module("core.v1.integrations.gemini.dependency")
            importlib.reload(module)

        self.assertTrue(callable(module.get_ai_provider))


if __name__ == "__main__":
    unittest.main()
