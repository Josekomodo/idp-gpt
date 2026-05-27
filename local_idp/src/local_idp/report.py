from __future__ import annotations

from local_idp.config import ExamConfig
from local_idp.models import CorrectionReport


def render_markdown(config: ExamConfig, report: CorrectionReport) -> str:
    lines = [
        f"# Correction Report: {config.id}",
        "",
        f"**Score:** {report.total_score:g} / {report.max_score:g}",
        "",
        "## Questions",
        "",
    ]
    for question in report.questions:
        lines.extend(
            [
                f"### {question.question_id}",
                "",
                f"- Score: {question.earned_points:g} / {question.max_points:g}",
                f"- Feedback: {question.feedback}",
            ]
        )
        if question.evidence:
            lines.append(f"- Evidence: {question.evidence}")
        if question.criteria:
            lines.extend(["", "| Criterion | Score | Feedback |", "| --- | ---: | --- |"])
            for criterion in question.criteria:
                lines.append(
                    "| "
                    f"{criterion.criterion_id} | "
                    f"{criterion.earned_points:g}/{criterion.max_points:g} | "
                    f"{criterion.feedback} |"
                )
        lines.append("")

    lines.extend(["## Rules", ""])
    for rule in report.rules:
        status = "PASS" if rule.passed else "FAIL"
        lines.append(f"- **{status}** `{rule.rule_id}`: {rule.message}")

    lines.extend(["", "## Overall Feedback", "", report.feedback, ""])
    return "\n".join(lines)
