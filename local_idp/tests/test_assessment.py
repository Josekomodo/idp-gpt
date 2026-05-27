from __future__ import annotations

import unittest

from local_idp.assessment import _add_deterministic_warnings
from local_idp.config import parse_config


class AssessmentTests(unittest.TestCase):
    def test_assessment_adds_missing_field_and_answer_warnings(self):
        config = parse_config(
            {
                "id": "exam",
                "fields": {"student_name": {"required": True}},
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
        extraction = {
            "fields": {"student_name": ""},
            "answers": {"q1": {"answer": "", "detected": False}},
        }
        assessment = {"warnings": []}

        _add_deterministic_warnings(config, extraction, assessment)

        self.assertIn("Required field missing: student_name", assessment["warnings"])
        self.assertIn("Answer missing or not detected: q1", assessment["warnings"])


if __name__ == "__main__":
    unittest.main()
