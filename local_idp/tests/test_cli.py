from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from local_idp.cli import main


class CliTests(unittest.TestCase):
    def test_cli_fails_without_openai_api_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            image = tmp_path / "page.jpg"
            image.write_bytes(b"fake")
            config = tmp_path / "config.json"
            config.write_text(
                json.dumps(
                    {
                        "id": "exam",
                        "questions": [
                            {
                                "id": "q1",
                                "type": "exact",
                                "max_points": 1,
                                "prompt": "2+2",
                                "expected_answer": "4",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            env = dict(os.environ)
            env.pop("OPENAI_API_KEY", None)
            stderr = io.StringIO()

            with patch.dict(os.environ, env, clear=True), redirect_stderr(stderr):
                exit_code = main(
                    [
                        "correct",
                        "--input",
                        str(image),
                        "--config",
                        str(config),
                        "--output",
                        str(tmp_path / "out"),
                    ]
                )

            self.assertEqual(exit_code, 1)
            self.assertIn("OPENAI_API_KEY is required", stderr.getvalue())

    def test_create_config_cli_invokes_discovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            solved = tmp_path / "solved.pdf"
            solved.write_bytes(b"fake")
            output = tmp_path / "config.yaml"
            stdout = io.StringIO()

            with patch(
                "local_idp.cli.create_config_from_solved_exam",
                return_value=output,
            ) as mocked, redirect_stdout(stdout):
                exit_code = main(
                    [
                        "create-config",
                        "--solved-exam",
                        str(solved),
                        "--output",
                        str(output),
                        "--exam-id",
                        "fyq_1bach",
                        "--subject",
                        "Fisica y Quimica",
                        "--level",
                        "1 Bachillerato",
                    ]
                )

            self.assertEqual(exit_code, 0)
            mocked.assert_called_once()
            kwargs = mocked.call_args.kwargs
            self.assertEqual(kwargs["solved_exam_path"], str(solved))
            self.assertEqual(kwargs["output_path"], str(output))
            self.assertEqual(kwargs["exam_id"], "fyq_1bach")


if __name__ == "__main__":
    unittest.main()
