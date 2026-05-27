from __future__ import annotations

import shutil
from pathlib import Path

from local_idp.models import Page


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}


class DocumentInputError(ValueError):
    """Raised when the local input document cannot be read."""


def load_pages(input_path: str | Path, output_dir: str | Path, dpi: int = 180) -> list[Page]:
    source = Path(input_path)
    if not source.exists():
        raise DocumentInputError(f"Input file does not exist: {source}")

    pages_dir = Path(output_dir) / "page_images"
    pages_dir.mkdir(parents=True, exist_ok=True)

    suffix = source.suffix.lower()
    if suffix == ".pdf":
        return _render_pdf(source, pages_dir, dpi)
    if suffix in IMAGE_EXTENSIONS:
        target = pages_dir / f"page_001{suffix}"
        shutil.copyfile(source, target)
        return [Page(page_number=1, image_path=target)]
    raise DocumentInputError("Only PDF, PNG, JPG, and JPEG inputs are supported")


def _render_pdf(path: Path, pages_dir: Path, dpi: int) -> list[Page]:
    try:
        import pypdfium2 as pdfium
    except ModuleNotFoundError as exc:
        raise DocumentInputError(
            "PDF inputs require pypdfium2. Install with: pip install -e ./local_idp"
        ) from exc

    pages: list[Page] = []
    pdf = pdfium.PdfDocument(str(path))
    scale = dpi / 72
    for index in range(len(pdf)):
        page = pdf[index]
        bitmap = page.render(scale=scale)
        image = bitmap.to_pil()
        image_path = pages_dir / f"page_{index + 1:03d}.jpg"
        image.save(image_path, format="JPEG", quality=90)
        pages.append(Page(page_number=index + 1, image_path=image_path))
    return pages
