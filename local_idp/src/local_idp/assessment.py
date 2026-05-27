from __future__ import annotations

import json
from typing import Any

from local_idp.config import ExamConfig
from local_idp.models import DocumentRun
from local_idp.schema import assessment_schema, validate_payload


class AssessmentService:
    def __init__(self, client):
        self.client = client

    def run(
        self,
        document: DocumentRun,
        config: ExamConfig,
        extraction: dict[str, Any],
    ) -> dict[str, Any]:
        schema = assessment_schema(config)
        payload = self.client.generate_json(
            model=config.models.extraction,
            system_prompt=(
                "You verify extraction quality for exam correction. Identify missing "
                "answers, weak OCR evidence, and configuration mismatch warnings."
            ),
            user_prompt="\n".join(
                [
                    f"Config ID: {config.id}",
                    "OCR text:",
                    document.pages_text(),
                    "Extraction JSON:",
                    json.dumps(extraction, ensure_ascii=False),
                    "Return confidence and warnings in the requested JSON shape.",
                ]
            ),
            schema=schema,
            schema_name="exam_assessment",
        )
        validate_payload(payload, schema)
        _add_deterministic_warnings(config, extraction, payload)
        return payload


def _add_deterministic_warnings(
    config: ExamConfig,
    extraction: dict[str, Any],
    assessment: dict[str, Any],
) -> None:
    warnings = assessment.setdefault("warnings", [])
    fields = extraction.get("fields", {})
    answers = extraction.get("answers", {})
    for field in config.fields.values():
        if field.required and not str(fields.get(field.name, "")).strip():
            warnings.append(f"Required field missing: {field.name}")
    for question in config.questions:
        answer = answers.get(question.id, {})
        if not answer.get("detected") or not str(answer.get("answer", "")).strip():
            warnings.append(f"Answer missing or not detected: {question.id}")
