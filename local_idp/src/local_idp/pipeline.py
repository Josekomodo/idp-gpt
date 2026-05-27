from __future__ import annotations

from pathlib import Path

from local_idp.assessment import AssessmentService
from local_idp.config import ExamConfig, load_config
from local_idp.document_io import load_pages
from local_idp.extraction import ExtractionService
from local_idp.grading import GradingService, report_to_dict
from local_idp.json_utils import write_json
from local_idp.models import DocumentRun
from local_idp.ocr import OcrService
from local_idp.openai_client import OpenAIResponsesClient
from local_idp.report import render_markdown


def run_correction(
    *,
    input_path: str | Path,
    config_path: str | Path,
    output_dir: str | Path,
    client=None,
) -> DocumentRun:
    config = load_config(config_path)
    return run_correction_with_config(
        input_path=input_path,
        config=config,
        output_dir=output_dir,
        client=client,
    )


def run_correction_with_config(
    *,
    input_path: str | Path,
    config: ExamConfig,
    output_dir: str | Path,
    client=None,
) -> DocumentRun:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    openai_client = client or OpenAIResponsesClient()

    document = DocumentRun(
        input_path=Path(input_path),
        output_dir=output,
        config_id=config.id,
        pages=load_pages(input_path, output),
    )

    document.pages = OcrService(openai_client).run(document.pages, config)
    write_json(output / "pages.json", [page.to_dict() for page in document.pages])

    extraction = ExtractionService(openai_client).run(document, config)
    write_json(output / "extraction.json", extraction)

    assessment = AssessmentService(openai_client).run(document, config, extraction)
    write_json(output / "assessment.json", assessment)

    grading = GradingService(openai_client).run(config, extraction, assessment)
    write_json(output / "grading.json", report_to_dict(grading))

    (output / "report.md").write_text(render_markdown(config, grading), encoding="utf-8")
    return document


def artifacts_exist(output_dir: str | Path) -> bool:
    output = Path(output_dir)
    return all(
        (output / name).exists()
        for name in [
            "pages.json",
            "extraction.json",
            "assessment.json",
            "grading.json",
            "report.md",
        ]
    )
