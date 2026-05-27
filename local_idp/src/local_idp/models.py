from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Page:
    page_number: int
    image_path: Path | None = None
    text: str = ""
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["image_path"] = str(self.image_path) if self.image_path else None
        return data


@dataclass
class DocumentRun:
    input_path: Path
    output_dir: Path
    config_id: str
    pages: list[Page] = field(default_factory=list)

    def pages_text(self) -> str:
        return "\n\n".join(
            f"<page number=\"{page.page_number}\">\n{page.text}\n</page>"
            for page in self.pages
        )


@dataclass
class FieldAssessment:
    confidence: float
    evidence: str = ""
    warnings: list[str] = field(default_factory=list)


@dataclass
class CriterionGrade:
    criterion_id: str
    earned_points: float
    max_points: float
    feedback: str
    evidence: str = ""


@dataclass
class QuestionGrade:
    question_id: str
    earned_points: float
    max_points: float
    feedback: str
    criteria: list[CriterionGrade] = field(default_factory=list)
    evidence: str = ""


@dataclass
class RuleResult:
    rule_id: str
    passed: bool
    message: str


@dataclass
class CorrectionReport:
    total_score: float
    max_score: float
    questions: list[QuestionGrade]
    rules: list[RuleResult]
    feedback: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
