from __future__ import annotations

import re
import tempfile
import unicodedata
from pathlib import Path
from typing import Any

from local_idp.config import DEFAULT_MODEL, ConfigError, parse_config
from local_idp.document_io import load_pages
from local_idp.json_utils import write_json
from local_idp.models import Page
from local_idp.openai_client import OpenAIResponsesClient
from local_idp.schema import ocr_schema, validate_payload


class DiscoveryError(ValueError):
    """Raised when an exam config cannot be discovered safely."""


def create_config_from_solved_exam(
    *,
    solved_exam_path: str | Path,
    output_path: str | Path,
    exam_id: str | None = None,
    subject: str | None = None,
    level: str | None = None,
    language: str = "es",
    model: str = DEFAULT_MODEL,
    client=None,
) -> Path:
    output = _resolve_output_path(output_path, exam_id, solved_exam_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    openai_client = client or OpenAIResponsesClient()

    with tempfile.TemporaryDirectory(prefix="local_idp_discovery_") as tmp:
        pages = load_pages(solved_exam_path, tmp)
        pages = _ocr_pages(openai_client, pages, model)
        raw_payload = _discover_exam_config(
            openai_client=openai_client,
            pages=pages,
            exam_id=exam_id,
            subject=subject,
            level=level,
            language=language,
            model=model,
        )

    validate_payload(raw_payload, _discovery_schema())
    config, warnings = _to_exam_config(
        raw_payload,
        solved_exam_path=Path(solved_exam_path),
        exam_id=exam_id,
        subject=subject,
        level=level,
        language=language,
        model=model,
    )
    parse_config(config)
    _write_config(output, config)
    _write_discovery_report(
        output.with_suffix(".discovery.md"),
        config=config,
        source=Path(solved_exam_path),
        output=output,
        warnings=warnings,
    )
    return output


def _ocr_pages(client, pages: list[Page], model: str) -> list[Page]:
    for page in pages:
        if not page.image_path:
            page.warnings.append("Missing page image")
            continue
        payload = client.generate_json(
            model=model,
            system_prompt=(
                "You are an OCR engine for corrected exams. Extract all visible text "
                "faithfully, including printed questions, teacher corrections, point "
                "values, answer keys, handwritten notes, units, formulas, and page "
                "references. Preserve reading order."
            ),
            user_prompt=(
                f"Extract clean OCR text from solved/corrected exam page {page.page_number}. "
                "Return only the requested JSON."
            ),
            schema=ocr_schema(),
            schema_name="page_ocr",
            image_paths=[page.image_path],
        )
        validate_payload(payload, ocr_schema())
        page.text = str(payload["text"])
        page.warnings.extend(str(item) for item in payload.get("warnings", []))
    return pages


def _discover_exam_config(
    *,
    openai_client,
    pages: list[Page],
    exam_id: str | None,
    subject: str | None,
    level: str | None,
    language: str,
    model: str,
) -> dict[str, Any]:
    schema = _discovery_schema()
    payload = openai_client.generate_json(
        model=model,
        system_prompt=(
            "You turn a solved or teacher-corrected exam into a local correction "
            "configuration. Infer only what is supported by the target YAML: student "
            "fields, questions, exact answers, and rubrics. Be conservative. Use "
            "exact questions only for short objective answers with an unambiguous "
            "expected answer. Use rubric questions for calculations, explanations, "
            "formula derivations, physics/chemistry exercises, partial credit, or any "
            "answer that may be equivalent in several forms."
        ),
        user_prompt="\n".join(
            [
                f"Requested config id: {exam_id or ''}",
                f"Subject: {subject or ''}",
                f"Level: {level or ''}",
                f"Language: {language}",
                "",
                "Target config rules:",
                "- Field names and question ids must be snake_case.",
                "- Include student_name as a required string field when the exam has a name area.",
                "- Question max_points must be the maximum score for that question.",
                "- Rubric criterion points must sum to the question max_points.",
                "- Do not invent questions that are not visible in the OCR text.",
                "- Add warnings for unclear points, ambiguous answer keys, missing solutions, or OCR doubts.",
                "- If this is a corrected student copy, infer from teacher marks/comments; do not treat a wrong student answer as expected unless the correction clearly states it.",
                "- For Physics and Chemistry calculations, prefer rubric criteria over exact string answers unless the answer is a short objective value.",
                "",
                "OCR text by page:",
                _pages_text(pages),
                "",
                "Return JSON matching the requested schema.",
            ]
        ),
        schema=schema,
        schema_name="exam_config_discovery",
    )
    return payload


def _to_exam_config(
    payload: dict[str, Any],
    *,
    solved_exam_path: Path,
    exam_id: str | None,
    subject: str | None,
    level: str | None,
    language: str,
    model: str,
) -> tuple[dict[str, Any], list[str]]:
    warnings = [str(item) for item in payload.get("warnings", [])]
    base_id = exam_id or payload.get("id") or solved_exam_path.stem
    config_id = _identifier(str(base_id), "exam_config")

    fields = _normalize_fields(payload.get("fields", []), warnings)
    questions = _normalize_questions(payload.get("questions", []), warnings)
    if not questions:
        raise DiscoveryError("No questions were discovered in the solved exam")

    max_score = round(sum(float(question["max_points"]) for question in questions), 4)
    rules = [
        {
            "id": f"required_{name}",
            "type": "required_field",
            "path": name,
        }
        for name, field in fields.items()
        if field.get("required")
    ]
    rules.append(
        {
            "id": "total_score_range",
            "type": "numeric_range",
            "path": "total_score",
            "min": 0,
            "max": max_score,
        }
    )

    config: dict[str, Any] = {
        "id": config_id,
        "language": language or str(payload.get("language") or "es"),
        "models": {
            "ocr": model,
            "extraction": model,
            "grading": model,
        },
        "fields": fields,
        "questions": questions,
        "rules": rules,
    }
    return config, warnings


def _normalize_fields(raw_fields: Any, warnings: list[str]) -> dict[str, dict[str, Any]]:
    fields: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(raw_fields if isinstance(raw_fields, list) else []):
        if not isinstance(item, dict):
            warnings.append(f"Ignored malformed field at index {index}")
            continue
        name = _identifier(str(item.get("name") or f"field_{index + 1}"), f"field_{index + 1}")
        if name in fields:
            name = _unique_name(name, fields)
        field_type = str(item.get("type") or "string").lower()
        if field_type not in {"string", "number", "integer", "boolean", "array", "object"}:
            warnings.append(f"Field '{name}' had unsupported type '{field_type}', using string")
            field_type = "string"
        fields[name] = {
            "type": field_type,
            "required": bool(item.get("required", False)),
            "description": str(item.get("description") or ""),
        }

    if "student_name" not in fields:
        fields = {
            "student_name": {
                "type": "string",
                "required": True,
                "description": "Nombre completo del alumno escrito en el examen.",
            },
            **fields,
        }
        warnings.append("Added default required field: student_name")
    return fields


def _normalize_questions(raw_questions: Any, warnings: list[str]) -> list[dict[str, Any]]:
    questions: list[dict[str, Any]] = []
    used_ids: set[str] = set()
    iterable = raw_questions if isinstance(raw_questions, list) else []
    for index, item in enumerate(iterable):
        if not isinstance(item, dict):
            warnings.append(f"Ignored malformed question at index {index}")
            continue
        question_id = _identifier(str(item.get("id") or f"q{index + 1}"), f"q{index + 1}")
        if question_id in used_ids:
            question_id = _unique_name(question_id, {name: {} for name in used_ids})
        used_ids.add(question_id)

        max_points = _positive_float(item.get("max_points"), default=1.0)
        question_type = str(item.get("type") or "rubric").lower()
        if question_type not in {"exact", "rubric"}:
            warnings.append(f"Question '{question_id}' had unsupported type '{question_type}', using rubric")
            question_type = "rubric"

        prompt = str(item.get("prompt") or f"Pregunta {index + 1}").strip()
        expected_answer = str(item.get("expected_answer") or "").strip()
        rubric = _normalize_rubric(item.get("rubric", []), max_points, question_id, warnings)
        for warning in item.get("warnings", []) or []:
            warnings.append(f"Question '{question_id}': {warning}")
        try:
            confidence = float(item.get("confidence", 1.0))
        except (TypeError, ValueError):
            confidence = 1.0
        if confidence < 0.7:
            warnings.append(
                f"Question '{question_id}' has low discovery confidence ({confidence})"
            )

        if question_type == "exact" and not expected_answer:
            warnings.append(
                f"Question '{question_id}' was exact but had no expected answer, converted to rubric"
            )
            question_type = "rubric"
        if question_type == "rubric" and not rubric:
            rubric = [
                {
                    "id": "answer_quality",
                    "points": max_points,
                    "description": "Evalua la respuesta segun la solucion corregida y concede credito parcial.",
                }
            ]
            warnings.append(f"Question '{question_id}' had no rubric, added a generic criterion")

        question: dict[str, Any] = {
            "id": question_id,
            "max_points": max_points,
            "type": question_type,
            "prompt": prompt,
        }
        if question_type == "exact":
            question["expected_answer"] = expected_answer
        else:
            question["rubric"] = rubric
        questions.append(question)
    return questions


def _normalize_rubric(
    raw_rubric: Any,
    max_points: float,
    question_id: str,
    warnings: list[str],
) -> list[dict[str, Any]]:
    criteria: list[dict[str, Any]] = []
    for index, item in enumerate(raw_rubric if isinstance(raw_rubric, list) else []):
        if not isinstance(item, dict):
            warnings.append(f"Ignored malformed rubric criterion {index} in '{question_id}'")
            continue
        criterion_id = _identifier(str(item.get("id") or f"criterion_{index + 1}"), f"criterion_{index + 1}")
        if any(existing["id"] == criterion_id for existing in criteria):
            criterion_id = _unique_name(criterion_id, {criterion["id"]: {} for criterion in criteria})
        points = _positive_float(item.get("points"), default=0.0)
        if points <= 0:
            warnings.append(f"Ignored zero-point rubric criterion '{criterion_id}' in '{question_id}'")
            continue
        criteria.append(
            {
                "id": criterion_id,
                "points": points,
                "description": str(item.get("description") or ""),
            }
        )

    total = sum(float(item["points"]) for item in criteria)
    if criteria and abs(total - max_points) > 0.0001:
        criteria = _scale_rubric(criteria, max_points)
        warnings.append(
            f"Rubric points for '{question_id}' were normalized to sum {max_points}"
        )
    return criteria


def _scale_rubric(criteria: list[dict[str, Any]], max_points: float) -> list[dict[str, Any]]:
    total = sum(float(item["points"]) for item in criteria)
    if total <= 0:
        return criteria
    scaled: list[dict[str, Any]] = []
    running = 0.0
    for index, item in enumerate(criteria):
        if index == len(criteria) - 1:
            points = round(max_points - running, 4)
        else:
            points = round(float(item["points"]) * max_points / total, 4)
            running += points
        scaled.append({**item, "points": points})
    return scaled


def _write_config(path: Path, config: dict[str, Any]) -> None:
    if path.suffix.lower() == ".json":
        write_json(path, config)
        return
    try:
        import yaml
    except ModuleNotFoundError as exc:
        raise ConfigError(
            "YAML config generation requires PyYAML. Install with: pip install -e ./local_idp"
        ) from exc
    path.write_text(
        yaml.safe_dump(config, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )


def _write_discovery_report(
    path: Path,
    *,
    config: dict[str, Any],
    source: Path,
    output: Path,
    warnings: list[str],
) -> None:
    lines = [
        f"# Config Discovery Report: {config['id']}",
        "",
        f"Source solved exam: `{source}`",
        f"Generated config: `{output}`",
        f"Questions: {len(config['questions'])}",
        f"Max score: {sum(float(item['max_points']) for item in config['questions'])}",
        "",
        "## Questions",
        "",
    ]
    for question in config["questions"]:
        lines.append(
            f"- `{question['id']}` ({question['type']}, {question['max_points']} pts): {question['prompt']}"
        )
        if question["type"] == "exact":
            lines.append(f"  Expected answer: {question.get('expected_answer', '')}")
        else:
            for criterion in question.get("rubric", []):
                lines.append(
                    f"  - `{criterion['id']}` ({criterion['points']} pts): {criterion['description']}"
                )

    lines.extend(["", "## Review Warnings", ""])
    if warnings:
        lines.extend(f"- {warning}" for warning in warnings)
    else:
        lines.append("- No warnings.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _resolve_output_path(
    output_path: str | Path,
    exam_id: str | None,
    solved_exam_path: str | Path,
) -> Path:
    output = Path(output_path)
    if output.suffix.lower() in {".yaml", ".yml", ".json"}:
        return output
    config_id = _identifier(str(exam_id or Path(solved_exam_path).stem), "exam_config")
    return output / f"{config_id}.yaml"


def _pages_text(pages: list[Page]) -> str:
    return "\n\n".join(
        f"<page number=\"{page.page_number}\">\n{page.text}\n</page>" for page in pages
    )


def _positive_float(value: Any, default: float) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    if result <= 0:
        return default
    return round(result, 4)


def _identifier(value: str, default: str) -> str:
    ascii_text = (
        unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    )
    identifier = re.sub(r"[^a-zA-Z0-9]+", "_", ascii_text).strip("_").lower()
    if not identifier:
        return default
    if identifier[0].isdigit():
        identifier = f"q_{identifier}"
    return identifier


def _unique_name(base: str, existing: dict[str, Any]) -> str:
    index = 2
    candidate = f"{base}_{index}"
    while candidate in existing:
        index += 1
        candidate = f"{base}_{index}"
    return candidate


def _discovery_schema() -> dict[str, Any]:
    rubric_item = {
        "type": "object",
        "properties": {
            "id": {"type": "string"},
            "points": {"type": "number"},
            "description": {"type": "string"},
        },
        "required": ["id", "points", "description"],
        "additionalProperties": False,
    }
    evidence_item = {
        "type": "object",
        "properties": {
            "page_number": {"type": "integer"},
            "text": {"type": "string"},
        },
        "required": ["page_number", "text"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {
            "id": {"type": "string"},
            "language": {"type": "string"},
            "fields": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "type": {"type": "string"},
                        "required": {"type": "boolean"},
                        "description": {"type": "string"},
                    },
                    "required": ["name", "type", "required", "description"],
                    "additionalProperties": False,
                },
            },
            "questions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "max_points": {"type": "number"},
                        "type": {"type": "string", "enum": ["exact", "rubric"]},
                        "prompt": {"type": "string"},
                        "expected_answer": {"type": "string"},
                        "rubric": {"type": "array", "items": rubric_item},
                        "evidence": {"type": "array", "items": evidence_item},
                        "confidence": {"type": "number"},
                        "warnings": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": [
                        "id",
                        "max_points",
                        "type",
                        "prompt",
                        "expected_answer",
                        "rubric",
                        "evidence",
                        "confidence",
                        "warnings",
                    ],
                    "additionalProperties": False,
                },
            },
            "warnings": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["id", "language", "fields", "questions", "warnings"],
        "additionalProperties": False,
    }
