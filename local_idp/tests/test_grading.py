from __future__ import annotations

import unittest

from local_idp.config import parse_config
from local_idp.grading import GradingService


class FakeRubricClient:
    def generate_json(self, *, schema_name, **kwargs):
        assert schema_name == "rubric_grade_q2"
        return {
            "criteria": [
                {
                    "criterion_id": "formula",
                    "earned_points": 1,
                    "feedback": "Formula included.",
                    "evidence": "a^2 + b^2 = c^2",
                },
                {
                    "criterion_id": "explanation",
                    "earned_points": 1.5,
                    "feedback": "Explains right triangles only partially.",
                    "evidence": "triangulos",
                },
            ],
            "overall_feedback": "Partial explanation.",
        }


def _config():
    return parse_config(
        {
            "id": "math",
            "fields": {"student_name": {"required": True}},
            "questions": [
                {
                    "id": "q1",
                    "type": "exact",
                    "max_points": 2,
                    "prompt": "2+2",
                    "expected_answer": "4",
                },
                {
                    "id": "q2",
                    "type": "rubric",
                    "max_points": 4,
                    "prompt": "Pitagoras",
                    "rubric": [
                        {
                            "id": "formula",
                            "points": 1,
                            "description": "Formula",
                        },
                        {
                            "id": "explanation",
                            "points": 3,
                            "description": "Explanation",
                        },
                    ],
                },
            ],
            "rules": [
                {"id": "required_student_name", "type": "required_field", "path": "student_name"},
                {
                    "id": "total_score_range",
                    "type": "numeric_range",
                    "path": "total_score",
                    "min": 0,
                    "max": 6,
                },
            ],
        }
    )


class GradingTests(unittest.TestCase):
    def test_grading_combines_exact_and_rubric_scores(self):
        extraction = {
            "fields": {"student_name": "Ana"},
            "answers": {
                "q1": {"answer": "4", "detected": True, "evidence": []},
                "q2": {
                    "answer": "a^2 + b^2 = c^2 en triangulos",
                    "detected": True,
                    "evidence": [],
                },
            },
        }

        report = GradingService(FakeRubricClient()).run(_config(), extraction, {})

        self.assertEqual(report.total_score, 4.5)
        self.assertEqual(report.max_score, 6)
        self.assertTrue(all(rule.passed for rule in report.rules))

    def test_required_field_rule_fails_when_student_name_missing(self):
        extraction = {
            "fields": {"student_name": ""},
            "answers": {
                "q1": {"answer": "4", "detected": True, "evidence": []},
                "q2": {"answer": "", "detected": False, "evidence": []},
            },
        }

        report = GradingService(FakeRubricClient()).run(_config(), extraction, {})

        self.assertTrue(
            any(
                rule.rule_id == "required_student_name" and not rule.passed
                for rule in report.rules
            )
        )


if __name__ == "__main__":
    unittest.main()
