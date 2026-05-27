from __future__ import annotations

from typing import Any

from local_idp.config import ExamConfig


def extraction_schema(config: ExamConfig) -> dict[str, Any]:
    field_properties = {
        name: _json_type(field.type) for name, field in config.fields.items()
    }
    answer_properties = {
        question.id: {
            "type": "object",
            "properties": {
                "answer": {"type": "string"},
                "detected": {"type": "boolean"},
                "evidence": {
                    "type": "array",
                    "items": _evidence_schema(),
                },
            },
            "required": ["answer", "detected", "evidence"],
            "additionalProperties": False,
        }
        for question in config.questions
    }
    return {
        "type": "object",
        "properties": {
            "fields": {
                "type": "object",
                "properties": field_properties,
                "required": list(field_properties),
                "additionalProperties": False,
            },
            "answers": {
                "type": "object",
                "properties": answer_properties,
                "required": list(answer_properties),
                "additionalProperties": False,
            },
            "compatibility": {
                "type": "object",
                "properties": {
                    "score": {"type": "number"},
                    "warnings": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["score", "warnings"],
                "additionalProperties": False,
            },
        },
        "required": ["fields", "answers", "compatibility"],
        "additionalProperties": False,
    }


def assessment_schema(config: ExamConfig) -> dict[str, Any]:
    assessment_item = {
        "type": "object",
        "properties": {
            "confidence": {"type": "number"},
            "evidence": {"type": "string"},
            "warnings": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["confidence", "evidence", "warnings"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {
            "field_assessments": {
                "type": "object",
                "properties": {name: assessment_item for name in config.fields},
                "required": list(config.fields),
                "additionalProperties": False,
            },
            "question_assessments": {
                "type": "object",
                "properties": {q.id: assessment_item for q in config.questions},
                "required": [q.id for q in config.questions],
                "additionalProperties": False,
            },
            "warnings": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["field_assessments", "question_assessments", "warnings"],
        "additionalProperties": False,
    }


def ocr_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "page_number": {"type": "integer"},
            "text": {"type": "string"},
            "warnings": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["page_number", "text", "warnings"],
        "additionalProperties": False,
    }


def rubric_schema(criteria: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "criteria": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "criterion_id": {"type": "string"},
                        "earned_points": {"type": "number"},
                        "feedback": {"type": "string"},
                        "evidence": {"type": "string"},
                    },
                    "required": [
                        "criterion_id",
                        "earned_points",
                        "feedback",
                        "evidence",
                    ],
                    "additionalProperties": False,
                },
            },
            "overall_feedback": {"type": "string"},
        },
        "required": ["criteria", "overall_feedback"],
        "additionalProperties": False,
    }


def validate_payload(payload: dict[str, Any], schema: dict[str, Any]) -> None:
    try:
        import jsonschema
    except ModuleNotFoundError:
        _validate_required(payload, schema, path="$")
        return
    jsonschema.validate(payload, schema)


def _validate_required(value: Any, schema: dict[str, Any], path: str) -> None:
    if schema.get("type") == "object":
        if not isinstance(value, dict):
            raise ValueError(f"{path} must be an object")
        for key in schema.get("required", []):
            if key not in value:
                raise ValueError(f"{path}.{key} is required")
        for key, child_schema in schema.get("properties", {}).items():
            if key in value:
                _validate_required(value[key], child_schema, f"{path}.{key}")
    elif schema.get("type") == "array":
        if not isinstance(value, list):
            raise ValueError(f"{path} must be an array")
        item_schema = schema.get("items")
        if item_schema:
            for index, item in enumerate(value):
                _validate_required(item, item_schema, f"{path}[{index}]")


def _json_type(type_name: str) -> dict[str, Any]:
    if type_name in {"number", "integer", "boolean", "array", "object"}:
        return {"type": type_name}
    return {"type": "string"}


def _evidence_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "page_number": {"type": "integer"},
            "text": {"type": "string"},
        },
        "required": ["page_number", "text"],
        "additionalProperties": False,
    }
