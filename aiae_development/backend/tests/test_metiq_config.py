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
        self.assertFalse(
            any(key.endswith("_MAX_OUTPUT_TOKENS") for key in type(config).model_fields)
        )
        self.assertNotIn(
            "GEMINI_REQUIREMENTS_MAX_OUTPUT_TOKENS", type(config).model_fields
        )
        self.assertNotIn(
            "GEMINI_TEST_CASES_MAX_OUTPUT_TOKENS", type(config).model_fields
        )
        self.assertEqual(config.GEMINI_THINKING_LEVEL, "medium")
        self.assertEqual(config.GEMINI_COMPLEX_THINKING_LEVEL, "high")
        self.assertEqual(config.GEMINI_DESIGN_THINKING_LEVEL, "medium")
        self.assertEqual(config.GEMINI_FLOW_ARCHITECTURE_THINKING_LEVEL, "high")
        self.assertEqual(config.GEMINI_REVIEW_THINKING_LEVEL, "medium")
        self.assertEqual(
            config.GEMINI_CLARIFICATION_PROMPT_VERSION,
            "clarification-v22",
        )
        self.assertEqual(config.GEMINI_CLARIFICATION_THINKING_LEVEL, "medium")
        self.assertEqual(
            config.GEMINI_CONTEXT_CHAT_PROMPT_VERSION,
            "context-chat-v18",
        )
        self.assertEqual(
            config.GEMINI_CONTEXT_PACKAGE_PROMPT_VERSION,
            "context-package-v30",
        )
        self.assertEqual(config.GEMINI_REQUIREMENTS_PROMPT_VERSION, "requirements-v31")
        self.assertEqual(config.GEMINI_TEST_CASES_PROMPT_VERSION, "test-cases-v29")
        self.assertEqual(config.GEMINI_HISTORY_MESSAGE_LIMIT, 40)
        self.assertEqual(config.GEMINI_MAX_SOURCE_ARTIFACTS, 20)
        self.assertEqual(config.GEMINI_MAX_SOURCE_CHARACTERS, 300_000)
        self.assertEqual(config.GEMINI_EVIDENCE_MAX_CONCURRENCY, 8)
        self.assertNotIn("GEMINI_TIMEOUT_SECONDS", type(config).model_fields)
        self.assertNotIn("GEMINI_MAX_LARGE_SOURCE_ARTIFACTS", type(config).model_fields)
        self.assertNotIn("GEMINI_MAX_CORPUS_CHARACTERS", type(config).model_fields)
        self.assertFalse(config.GEMINI_ALLOW_UNSCANNED_SOURCES_IN_DEVELOPMENT)
        self.assertNotIn("GOOGLE_API_KEY", type(config).model_fields)
        self.assertNotIn("GEMINI_API_KEY", type(config).model_fields)

    def test_reasoning_defaults_and_explicit_overrides(self):
        from config.v1.metiq_config import GeminiConfig

        with patch.dict(os.environ, {}, clear=True):
            high = GeminiConfig(_env_file=None, GEMINI_THINKING_LEVEL="high")
            self.assertEqual(high.GEMINI_DESIGN_THINKING_LEVEL, "high")
            prod = GeminiConfig(_env_file=None, APP_ENVIRONMENT="production")
            self.assertEqual(prod.GEMINI_THINKING_LEVEL, "medium")
            self.assertEqual(prod.GEMINI_REVIEW_THINKING_LEVEL, "medium")
            self.assertEqual(prod.GEMINI_ROUTING_THINKING_LEVEL, "medium")
            os.environ.update(
                GEMINI_THINKING_LEVEL="medium", GEMINI_REVIEW_THINKING_LEVEL="high"
            )
            dev = GeminiConfig(_env_file=None, APP_ENVIRONMENT="development")
            self.assertEqual(dev.GEMINI_THINKING_LEVEL, "medium")
            self.assertEqual(dev.GEMINI_REVIEW_THINKING_LEVEL, "high")
            self.assertEqual(dev.GEMINI_ROUTING_THINKING_LEVEL, "medium")

    def test_scoped_repair_defaults_to_development_and_allows_rollback(self):
        from config.v1.metiq_config import GeminiConfig

        with patch.dict(os.environ, {}, clear=True):
            dev = GeminiConfig(_env_file=None, APP_ENVIRONMENT="development")
            prod = GeminiConfig(_env_file=None, APP_ENVIRONMENT="production")
            self.assertTrue(dev.AIAE_MAPPING_SCOPED_REPAIR_ENABLED)
            self.assertFalse(prod.AIAE_MAPPING_SCOPED_REPAIR_ENABLED)
            os.environ["AIAE_MAPPING_SCOPED_REPAIR_ENABLED"] = "false"
            rolled_back = GeminiConfig(_env_file=None, APP_ENVIRONMENT="development")
            self.assertFalse(rolled_back.AIAE_MAPPING_SCOPED_REPAIR_ENABLED)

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
