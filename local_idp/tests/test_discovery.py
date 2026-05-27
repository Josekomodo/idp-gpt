from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from local_idp.config import load_config
from local_idp.discovery import create_config_from_solved_exam
from local_idp.models import Page


class FakeDiscoveryClient:
    def generate_json(self, *, schema_name, **kwargs):
        if schema_name == "page_ocr":
            return {
                "page_number": 1,
                "text": (
                    "Examen FyQ. Nombre: ______. "
                    "1) Unidad SI de fuerza (1 punto). Solucion: newton. "
                    "2) Segunda ley de Newton (4 puntos). Rubrica: formula 1, "
                    "magnitudes 1, explicacion 2."
                ),
                "warnings": [],
            }
        if schema_name == "exam_config_discovery":
            return {
                "id": "fyq_1bach_tema1",
                "language": "es",
                "fields": [
                    {
                        "name": "student_name",
                        "type": "string",
                        "required": True,
                        "description": "Nombre del alumno.",
                    }
                ],
                "questions": [
                    {
                        "id": "q1",
                        "max_points": 1,
                        "type": "exact",
                        "prompt": "Unidad SI de fuerza",
                        "expected_answer": "newton",
                        "rubric": [],
                        "evidence": [{"page_number": 1, "text": "Solucion: newton"}],
                        "confidence": 0.98,
                        "warnings": [],
                    },
                    {
                        "id": "q2",
                        "max_points": 4,
                        "type": "rubric",
                        "prompt": "Explica la segunda ley de Newton",
                        "expected_answer": "",
                        "rubric": [
                            {
                                "id": "formula",
                                "points": 1,
                                "description": "Incluye F = m a.",
                            },
                            {
                                "id": "magnitudes",
                                "points": 1,
                                "description": "Identifica fuerza, masa y aceleracion.",
                            },
                            {
                                "id": "explanation",
                                "points": 2,
                                "description": "Explica la relacion proporcional.",
                            },
                        ],
                        "evidence": [{"page_number": 1, "text": "Rubrica"}],
                        "confidence": 0.9,
                        "warnings": [],
                    },
                ],
                "warnings": [],
            }
        raise AssertionError(f"Unexpected schema: {schema_name}")


class DiscoveryTests(unittest.TestCase):
    def test_create_config_from_solved_exam_writes_valid_yaml_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            solved = tmp_path / "examen_corregido.jpg"
            solved.write_bytes(b"fake-image")
            output = tmp_path / "fyq.yaml"

            def fake_load_pages(input_path, output_dir):
                return [Page(page_number=1, image_path=solved)]

            with patch("local_idp.discovery.load_pages", fake_load_pages):
                created = create_config_from_solved_exam(
                    solved_exam_path=solved,
                    output_path=output,
                    exam_id="fyq_1bach_tema1",
                    subject="Fisica y Quimica",
                    level="1 Bachillerato",
                    client=FakeDiscoveryClient(),
                )

            self.assertEqual(created, output)
            config = load_config(output)
            self.assertEqual(config.id, "fyq_1bach_tema1")
            self.assertEqual(config.max_score, 5)
            self.assertEqual(config.questions[0].type, "exact")
            self.assertEqual(config.questions[1].type, "rubric")
            self.assertTrue((tmp_path / "fyq.discovery.md").exists())

    def test_create_config_accepts_output_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            solved = tmp_path / "examen.jpg"
            solved.write_bytes(b"fake-image")

            with patch(
                "local_idp.discovery.load_pages",
                lambda input_path, output_dir: [Page(page_number=1, image_path=solved)],
            ):
                created = create_config_from_solved_exam(
                    solved_exam_path=solved,
                    output_path=tmp_path / "configs",
                    exam_id="fyq_1bach_tema1",
                    client=FakeDiscoveryClient(),
                )

            self.assertEqual(created.name, "fyq_1bach_tema1.yaml")
            self.assertTrue(created.exists())


if __name__ == "__main__":
    unittest.main()
