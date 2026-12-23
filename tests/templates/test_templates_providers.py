import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from packages.pipeline.core import validators
from packages.providers import ai


class TemplatesProviders(unittest.TestCase):
    def test_style_templates(self):
        rows = json.loads(Path("packages/templates/styles.json").read_text())
        self.assertGreaterEqual(len(rows), 6)
        validator = validators["domain"].evolve(
            schema=validators["domain"].schema["$defs"]["StyleProfile"]
        )
        for row in rows:
            self.assertTrue(validator.is_valid(row), row.get("name"))

    def test_scene_templates(self):
        rows = json.loads(Path("packages/templates/scenes.json").read_text())
        self.assertGreaterEqual(len(rows), 6)
        self.assertTrue(all(set(r) >= {"id", "title", "theme", "elements"} for r in rows))

    def test_provider_status_no_key_leak(self):
        with patch.dict(os.environ, {}, clear=False):
            for name in ai.PROVIDERS:
                s = ai.status(name)
                self.assertNotIn("API_KEY", json.dumps(s))

    def test_provider_client_proxy(self):
        with patch.dict(
            os.environ,
            {
                "AI_GEMINI_API_KEY": "test",
                "AI_GEMINI_TEXT_MODEL": "gemini-3.8-flash",
                "AI_GEMINI_PROXY": "http://127.0.0.1:7897",
                "AI_DEEPSEEK_API_KEY": "test",
                "AI_DEEPSEEK_TEXT_MODEL": "deepseek-flash",
                "AI_DEEPSEEK_PROXY": "",
            },
        ):
            self.assertTrue(ai.status("gemini")["proxy"].startswith("http://127.0.0.1:7897"))
            self.assertEqual(ai.status("deepseek")["proxy"], "")
            self.assertTrue(ai.allowed("gemini", "text", "gemini-3.8-flash"))
            self.assertFalse(ai.allowed("gemini", "text", "other"))


if __name__ == "__main__":
    unittest.main()
