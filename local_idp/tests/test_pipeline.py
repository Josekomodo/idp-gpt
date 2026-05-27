from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from local_idp.config import parse_config
from local_idp.extraction import ExtractionService
from local_idp.models import Page
from local_idp.pipeline import artifacts_exist, run_correction_with_config


class FakeOpenAIClient:
    def generate_json(self, *, schema_name, **kwargs):
        if schema_name == "page_ocr":
            return {
                "page_number": 1,
                "text": "Nombre: Ana\nQ1: 4\nQ2: a^2 + b^2 = c^2 para triangulos rectangulos",
                "warnings": [],
            }
        if schema_name == "exam_extraction":
            return {
                "fields": {"student_name": "Ana", "student_id": ""},
                "answers": {
                    "q1": {
                        "answer": "4",
                        "detected": True,
                        "evidence": [{"page_number": 1, "text": "Q1: 4"}],
                    },
                    "q2": {
                        "answer": "a^2 + b^2 = c^2 para triangulos rectangulos",
                        "detected": True,
                        "evidence": [{"page_number": 1, "text": "Q2: a^2 + b^2"}],
                    },
                },
                "compatibility": {"score": 1.0, "warnings": []},
            }
        if schema_name == "exam_assessment":
            return {
                "field_assessments": {
                    "student_name": {"confidence": 0.99, "evidence": "Nombre: Ana", "warnings": []},
                    "student_id": {"confidence": 0.0, "evidence": "", "warnings": []},
                },
                "question_assessments": {
                    "q1": {"confidence": 0.99, "evidence": "Q1: 4", "warnings": []},
                    "q2": {"confidence": 0.9, "evidence": "Q2", "warnings": []},
                },
                "warnings": [],
            }
        if schema_name == "rubric_grade_q2":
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
                        "earned_points": 3,
                        "feedback": "Correct applicability.",
                        "evidence": "triangulos rectangulos",
                    },
                ],
                "overall_feedback": "Complete answer.",
            }
        raise AssertionError(f"Unexpected schema: {schema_name}")


class FakeIncompatibleExtractionClient:
    def generate_json(self, *, schema_name, **kwargs):
        self.schema_name = schema_name
        return {
            "fields": {"student_name": "", "student_id": ""},
            "answers": {
                "q1": {"answer": "", "detected": False, "evidence": []},
                "q2": {"answer": "", "detected": False, "evidence": []},
            },
            "compatibility": {
                "score": 0.1,
                "warnings": ["Document does not contain the configured questions"],
            },
        }


def _config():
    return parse_config(
        {
            "id": "math",
            "fields": {
                "student_name": {"type": "string", "required": True},
                "student_id": {"type": "string", "required": False},
            },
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
                        {"id": "formula", "points": 1, "description": "Formula"},
                        {"id": "explanation", "points": 3, "description": "Explanation"},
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


class PipelineTests(unittest.TestCase):
    def test_pipeline_writes_expected_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            image_path = tmp_path / "page.jpg"
            image_path.write_bytes(b"not-real-image-but-fake-client-does-not-read-it")

            def fake_load_pages(input_path, output_dir):
                return [Page(page_number=1, image_path=image_path)]

            with patch("local_idp.pipeline.load_pages", fake_load_pages):
                run_correction_with_config(
                    input_path=tmp_path / "exam.pdf",
                    config=_config(),
                    output_dir=tmp_path / "run",
                    client=FakeOpenAIClient(),
                )

            self.assertTrue(artifacts_exist(tmp_path / "run"))
            grading = json.loads(
                (tmp_path / "run" / "grading.json").read_text(encoding="utf-8")
            )
            self.assertEqual(grading["total_score"], 6)
            self.assertTrue(
                (tmp_path / "run" / "report.md")
                .read_text(encoding="utf-8")
                .startswith("# Correction Report: math")
            )

    def test_extraction_fails_for_incompatible_config(self):
        document = type(
            "Doc",
            (),
            {
                "pages_text": lambda self: "This is not the expected exam.",
            },
        )()

        with self.assertRaisesRegex(ValueError, "incompatible"):
            ExtractionService(FakeIncompatibleExtractionClient()).run(document, _config())


if __name__ == "__main__":
    unittest.main()
