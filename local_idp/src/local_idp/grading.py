from __future__ import annotations

import json
import re
from dataclasses import asdict
from typing import Any

from local_idp.config import ExamConfig, QuestionConfig, RuleConfig
from local_idp.models import CorrectionReport, CriterionGrade, QuestionGrade, RuleResult
from local_idp.schema import rubric_schema, validate_payload


class GradingService:
    def __init__(self, client):
        self.client = client

    def run(
        self,
        config: ExamConfig,
        extraction: dict[str, Any],
        assessment: dict[str, Any],
    ) -> CorrectionReport:
        answers = extraction.get("answers", {})
        questions: list[QuestionGrade] = []
        for question in config.questions:
            answer = answers.get(question.id, {})
            if question.type == "exact":
                questions.append(_grade_exact(question, answer))
            elif question.type == "rubric":
                questions.append(self._grade_rubric(config, question, answer, assessment))
            else:
                questions.append(
                    QuestionGrade(
                        question_id=question.id,
                        earned_points=0.0,
                        max_points=question.max_points,
                        feedback=f"Unsupported question type: {question.type}",
                    )
                )

        total_score = sum(item.earned_points for item in questions)
        report = CorrectionReport(
            total_score=round(total_score, 4),
            max_score=config.max_score,
            questions=questions,
            rules=[],
            feedback="",
        )
        report.rules = evaluate_rules(config.rules, extraction, report)
        report.feedback = _overall_feedback(report)
        return report

    def _grade_rubric(
        self,
        config: ExamConfig,
        question: QuestionConfig,
        answer: dict[str, Any],
        assessment: dict[str, Any],
    ) -> QuestionGrade:
        criteria = [
            {
                "id": criterion.id,
                "points": criterion.points,
                "description": criterion.description,
            }
            for criterion in question.rubric
        ]
        schema = rubric_schema(criteria)
        payload = self.client.generate_json(
            model=config.models.grading,
            system_prompt=(
                "You grade a student answer against a fixed rubric. Award no more "
                "than each criterion's maximum points. Use evidence from the answer."
            ),
            user_prompt="\n".join(
                [
                    f"Question ID: {question.id}",
                    f"Question prompt: {question.prompt}",
                    f"Student answer: {answer.get('answer', '')}",
                    "Rubric:",
                    json.dumps(criteria, ensure_ascii=False),
                    "Assessment context:",
                    json.dumps(
                        assessment.get("question_assessments", {}).get(question.id, {}),
                        ensure_ascii=False,
                    ),
                ]
            ),
            schema=schema,
            schema_name=f"rubric_grade_{question.id}",
        )
        validate_payload(payload, schema)

        max_by_id = {criterion.id: criterion.points for criterion in question.rubric}
        criterion_grades: list[CriterionGrade] = []
        for item in payload.get("criteria", []):
            criterion_id = str(item.get("criterion_id", ""))
            max_points = float(max_by_id.get(criterion_id, 0.0))
            earned = _clamp(float(item.get("earned_points", 0.0)), 0.0, max_points)
            criterion_grades.append(
                CriterionGrade(
                    criterion_id=criterion_id,
                    earned_points=earned,
                    max_points=max_points,
                    feedback=str(item.get("feedback", "")),
                    evidence=str(item.get("evidence", "")),
                )
            )

        # Ensure every configured criterion exists even if the model omitted it.
        returned = {item.criterion_id for item in criterion_grades}
        for criterion in question.rubric:
            if criterion.id not in returned:
                criterion_grades.append(
                    CriterionGrade(
                        criterion_id=criterion.id,
                        earned_points=0.0,
                        max_points=criterion.points,
                        feedback="Criterion was not graded by the model.",
                    )
                )

        earned_total = _clamp(
            sum(item.earned_points for item in criterion_grades),
            0.0,
            question.max_points,
        )
        return QuestionGrade(
            question_id=question.id,
            earned_points=round(earned_total, 4),
            max_points=question.max_points,
            feedback=str(payload.get("overall_feedback", "")),
            criteria=criterion_grades,
            evidence=_evidence_text(answer),
        )


def evaluate_rules(
    rules: list[RuleConfig],
    extraction: dict[str, Any],
    report: CorrectionReport,
) -> list[RuleResult]:
    context = {
        "fields": extraction.get("fields", {}),
        "answers": extraction.get("answers", {}),
        "total_score": report.total_score,
        "max_score": report.max_score,
    }
    results: list[RuleResult] = []
    for rule in rules:
        value = _get_path(context, rule.path)
        if rule.type == "required_field":
            passed = value is not None and str(value).strip() != ""
            message = "present" if passed else f"missing required value at {rule.path}"
        elif rule.type == "numeric_range":
            try:
                numeric = float(value)
                passed = (rule.min is None or numeric >= rule.min) and (
                    rule.max is None or numeric <= rule.max
                )
                message = f"{numeric} within range"
            except (TypeError, ValueError):
                passed = False
                message = f"value at {rule.path} is not numeric"
        elif rule.type == "exact":
            passed = _normalize(str(value)) == _normalize(str(rule.expected))
            message = "matches expected value" if passed else "does not match expected value"
        elif rule.type == "one_of":
            passed = value in rule.options
            message = "allowed value" if passed else f"value must be one of {rule.options}"
        else:
            passed = False
            message = f"unsupported rule type: {rule.type}"
        results.append(RuleResult(rule_id=rule.id, passed=passed, message=message))
    return results


def _grade_exact(question: QuestionConfig, answer: dict[str, Any]) -> QuestionGrade:
    student_answer = str(answer.get("answer", ""))
    expected = str(question.expected_answer)
    matched = _normalize(student_answer) == _normalize(expected)
    earned = question.max_points if matched else 0.0
    feedback = "Correct answer." if matched else f"Expected '{expected}'."
    return QuestionGrade(
        question_id=question.id,
        earned_points=earned,
        max_points=question.max_points,
        feedback=feedback,
        evidence=_evidence_text(answer),
    )


def _evidence_text(answer: dict[str, Any]) -> str:
    evidence = answer.get("evidence") or []
    if not evidence:
        return ""
    return "; ".join(str(item.get("text", "")) for item in evidence if isinstance(item, dict))


def _normalize(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().lower())


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(value, maximum))


def _get_path(context: dict[str, Any], path: str) -> Any:
    if path in context:
        return context[path]
    if path in context.get("fields", {}):
        return context["fields"][path]

    value: Any = context
    for part in path.split("."):
        if isinstance(value, dict) and part in value:
            value = value[part]
        else:
            return None
    return value


def _overall_feedback(report: CorrectionReport) -> str:
    failed_rules = [rule for rule in report.rules if not rule.passed]
    if failed_rules:
        return f"Correction completed with {len(failed_rules)} rule warning(s)."
    return "Correction completed successfully."


def report_to_dict(report: CorrectionReport) -> dict[str, Any]:
    return asdict(report)
