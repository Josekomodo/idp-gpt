from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from local_idp.env import load_env_files


class EnvTests(unittest.TestCase):
    def test_load_explicit_env_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text("OPENAI_API_KEY=sk-test\n", encoding="utf-8")

            with patch.dict(os.environ, {}, clear=True):
                loaded = load_env_files(env_file)

                self.assertIn(env_file.resolve(), loaded)
                self.assertEqual(os.environ["OPENAI_API_KEY"], "sk-test")

    def test_existing_environment_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text("OPENAI_API_KEY=sk-file\n", encoding="utf-8")

            with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-shell"}, clear=True):
                load_env_files(env_file)

                self.assertEqual(os.environ["OPENAI_API_KEY"], "sk-shell")


if __name__ == "__main__":
    unittest.main()
