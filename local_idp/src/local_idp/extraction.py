from __future__ import annotations

import json
from typing import Any

from local_idp.config import ExamConfig
from local_idp.models import DocumentRun
from local_idp.schema import extraction_schema, validate_payload


class ExtractionService:
    def __init__(self, client):
        self.client = client

    def run(self, document: DocumentRun, config: ExamConfig) -> dict[str, Any]:
        schema = extraction_schema(config)
        payload = self.client.generate_json(
            model=config.models.extraction,
            system_prompt=(
                "You extract structured data from student exams. Do not grade. "
                "Transcribe student answers and cite short evidence snippets."
            ),
            user_prompt=_build_prompt(document, config),
            schema=schema,
            schema_name="exam_extraction",
        )
        validate_payload(payload, schema)
        _validate_compatibility(payload)
        return payload


def _build_prompt(document: DocumentRun, config: ExamConfig) -> str:
    field_lines = [
        f"- {name}: type={field.type}, required={field.required}. {field.description}"
        for name, field in config.fields.items()
    ]
    question_lines = [
        f"- {question.id}: {question.prompt} (type={question.type})"
        for question in config.questions
    ]
    return "\n".join(
        [
            f"Config ID: {config.id}",
            f"Language: {config.language}",
            "Extract these student fields:",
            "\n".join(field_lines) or "- none",
            "Extract answers for these questions:",
            "\n".join(question_lines),
            "Document OCR text:",
            document.pages_text(),
            "Return JSON matching this schema:",
            json.dumps(extraction_schema(config), ensure_ascii=False),
        ]
    )


def _validate_compatibility(payload: dict[str, Any], threshold: float = 0.5) -> None:
    compatibility = payload.get("compatibility", {})
    try:
        score = float(compatibility.get("score", 1.0))
    except (TypeError, ValueError):
        raise ValueError("Extraction compatibility score is not numeric")
    if score < threshold:
        warnings = "; ".join(str(item) for item in compatibility.get("warnings", []))
        detail = f": {warnings}" if warnings else ""
        raise ValueError(
            f"Input document appears incompatible with the selected config{detail}"
        )
