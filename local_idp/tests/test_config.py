from __future__ import annotations

import unittest

from local_idp.config import ConfigError, parse_config


class ConfigTests(unittest.TestCase):
    def test_parse_minimal_config_defaults_models(self):
        config = parse_config(
            {
                "id": "exam_v1",
                "fields": {"student_name": {"type": "string", "required": True}},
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
        )

        self.assertEqual(config.id, "exam_v1")
        self.assertEqual(config.language, "es")
        self.assertEqual(config.models.ocr, "gpt-5.4-mini")
        self.assertEqual(config.max_score, 1)

    def test_parse_config_rejects_missing_question_answer(self):
        with self.assertRaisesRegex(ConfigError, "expected_answer"):
            parse_config(
                {
                    "id": "exam_v1",
                    "questions": [
                        {
                            "id": "q1",
                            "type": "exact",
                            "max_points": 1,
                            "prompt": "2+2",
                        }
                    ],
                }
            )


if __name__ == "__main__":
    unittest.main()
