from __future__ import annotations

from local_idp.config import ExamConfig
from local_idp.models import Page
from local_idp.schema import ocr_schema, validate_payload


class OcrService:
    def __init__(self, client):
        self.client = client

    def run(self, pages: list[Page], config: ExamConfig) -> list[Page]:
        for page in pages:
            if not page.image_path:
                page.warnings.append("Missing page image")
                continue
            payload = self.client.generate_json(
                model=config.models.ocr,
                system_prompt=(
                    "You are an OCR engine for exam correction. Extract all visible "
                    "text faithfully. Preserve question numbers, calculations, "
                    "crossed-out text when relevant, and reading order."
                ),
                user_prompt=(
                    f"Extract clean OCR text from page {page.page_number}. "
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
