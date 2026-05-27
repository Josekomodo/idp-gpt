from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


DEFAULT_MODEL = "gpt-5.4-mini"


@dataclass(frozen=True)
class ModelConfig:
    ocr: str = DEFAULT_MODEL
    extraction: str = DEFAULT_MODEL
    grading: str = DEFAULT_MODEL


@dataclass(frozen=True)
class FieldConfig:
    name: str
    type: str = "string"
    required: bool = False
    description: str = ""


@dataclass(frozen=True)
class RubricCriterion:
    id: str
    points: float
    description: str


@dataclass(frozen=True)
class QuestionConfig:
    id: str
    max_points: float
    type: str
    prompt: str
    expected_answer: str | None = None
    rubric: list[RubricCriterion] = field(default_factory=list)


@dataclass(frozen=True)
class RuleConfig:
    id: str
    type: str
    path: str
    expected: Any = None
    options: list[Any] = field(default_factory=list)
    min: float | None = None
    max: float | None = None


@dataclass(frozen=True)
class ExamConfig:
    id: str
    language: str
    models: ModelConfig
    fields: dict[str, FieldConfig]
    questions: list[QuestionConfig]
    rules: list[RuleConfig] = field(default_factory=list)

    @property
    def max_score(self) -> float:
        return sum(question.max_points for question in self.questions)


class ConfigError(ValueError):
    """Raised when an exam configuration is invalid."""


def load_config(path: str | Path) -> ExamConfig:
    config_path = Path(path)
    raw = _load_raw_config(config_path)
    return parse_config(raw)


def parse_config(raw: dict[str, Any]) -> ExamConfig:
    _require_keys(raw, ["id", "questions"], "config")
    models_raw = raw.get("models") or {}
    models = ModelConfig(
        ocr=str(models_raw.get("ocr", DEFAULT_MODEL)),
        extraction=str(models_raw.get("extraction", DEFAULT_MODEL)),
        grading=str(models_raw.get("grading", DEFAULT_MODEL)),
    )

    fields: dict[str, FieldConfig] = {}
    for name, field_raw in (raw.get("fields") or {}).items():
        if not isinstance(field_raw, dict):
            raise ConfigError(f"Field '{name}' must be an object")
        fields[name] = FieldConfig(
            name=name,
            type=str(field_raw.get("type", "string")),
            required=bool(field_raw.get("required", False)),
            description=str(field_raw.get("description", "")),
        )

    questions = [_parse_question(item) for item in raw.get("questions") or []]
    if not questions:
        raise ConfigError("At least one question is required")

    rules = [_parse_rule(item) for item in raw.get("rules") or []]
    return ExamConfig(
        id=str(raw["id"]),
        language=str(raw.get("language", "es")),
        models=models,
        fields=fields,
        questions=questions,
        rules=rules,
    )


def _load_raw_config(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise ConfigError(f"Config file does not exist: {path}")

    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        data = json.loads(text)
    else:
        try:
            import yaml
        except ModuleNotFoundError as exc:
            raise ConfigError(
                "YAML configs require PyYAML. Install with: pip install -e ./local_idp"
            ) from exc
        data = yaml.safe_load(text)

    if not isinstance(data, dict):
        raise ConfigError("Config root must be an object")
    return data


def _parse_question(raw: dict[str, Any]) -> QuestionConfig:
    if not isinstance(raw, dict):
        raise ConfigError("Each question must be an object")
    _require_keys(raw, ["id", "max_points", "type", "prompt"], "question")

    rubric = [
        RubricCriterion(
            id=str(item["id"]),
            points=float(item["points"]),
            description=str(item["description"]),
        )
        for item in raw.get("rubric", []) or []
    ]
    question_type = str(raw["type"])
    if question_type == "exact" and raw.get("expected_answer") is None:
        raise ConfigError(f"Question '{raw['id']}' of type exact needs expected_answer")
    if question_type == "rubric" and not rubric:
        raise ConfigError(f"Question '{raw['id']}' of type rubric needs rubric items")

    return QuestionConfig(
        id=str(raw["id"]),
        max_points=float(raw["max_points"]),
        type=question_type,
        prompt=str(raw["prompt"]),
        expected_answer=(
            str(raw["expected_answer"]) if raw.get("expected_answer") is not None else None
        ),
        rubric=rubric,
    )


def _parse_rule(raw: dict[str, Any]) -> RuleConfig:
    if not isinstance(raw, dict):
        raise ConfigError("Each rule must be an object")
    _require_keys(raw, ["id", "type", "path"], "rule")
    return RuleConfig(
        id=str(raw["id"]),
        type=str(raw["type"]),
        path=str(raw["path"]),
        expected=raw.get("expected"),
        options=list(raw.get("options") or []),
        min=float(raw["min"]) if raw.get("min") is not None else None,
        max=float(raw["max"]) if raw.get("max") is not None else None,
    )


def _require_keys(raw: dict[str, Any], keys: list[str], label: str) -> None:
    missing = [key for key in keys if key not in raw]
    if missing:
        raise ConfigError(f"Missing {label} key(s): {', '.join(missing)}")
