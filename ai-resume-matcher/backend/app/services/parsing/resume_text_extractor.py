from __future__ import annotations

import io
import re
from dataclasses import dataclass
from pathlib import Path

import pdfplumber
from docx import Document
from sqlalchemy.orm import Session

from app.db.models import Resume

_PDF_FILE_TYPE = "application/pdf"
_DOCX_FILE_TYPE = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
)
_MARKDOWN_FILE_TYPES = {"text/markdown"}
_TEXT_FILE_TYPES = {"text/plain"}
_SECTION_ALIASES = {
    "summary": {"summary", "profile", "professional summary", "objective"},
    "experience": {"experience", "work experience", "employment", "employment history"},
    "education": {"education", "academic background"},
    "skills": {"skills", "technical skills", "core skills"},
    "projects": {"projects", "portfolio"},
    "certifications": {"certifications", "licenses", "licenses & certifications"},
}


@dataclass(frozen=True)
class ResumeTextExtractionResult:
    text: str
    character_count: int
    detected_sections: list[str]
    extraction_warnings: list[str]


def extract_resume_text(
    file_bytes: bytes,
    file_type: str,
    filename: str | None = None,
) -> ResumeTextExtractionResult:
    warnings: list[str] = []
    raw_text = _extract_raw_text(file_bytes, file_type, filename, warnings)
    text = normalize_whitespace(raw_text)

    if not text:
        warnings.append("No text could be extracted from the resume.")

    return ResumeTextExtractionResult(
        text=text,
        character_count=len(text),
        detected_sections=_detect_sections(text),
        extraction_warnings=warnings,
    )


def extract_and_update_resume_text(
    db: Session,
    resume: Resume,
    file_bytes: bytes,
) -> ResumeTextExtractionResult:
    result = extract_resume_text(
        file_bytes=file_bytes,
        file_type=resume.file_type,
        filename=resume.original_filename,
    )
    resume.raw_text = result.text
    db.add(resume)
    return result


def normalize_whitespace(text: str) -> str:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [
        re.sub(r"[ \t\f\v]+", " ", line).strip()
        for line in normalized.split("\n")
    ]
    return "\n".join(line for line in lines if line).strip()


def _extract_raw_text(
    file_bytes: bytes,
    file_type: str,
    filename: str | None,
    warnings: list[str],
) -> str:
    normalized_file_type = file_type.lower()
    suffix = Path(filename or "").suffix.lower()

    if normalized_file_type == _PDF_FILE_TYPE or suffix == ".pdf":
        return _extract_pdf_text(file_bytes, warnings)

    if normalized_file_type == _DOCX_FILE_TYPE or suffix == ".docx":
        return _extract_docx_text(file_bytes, warnings)

    if normalized_file_type in _MARKDOWN_FILE_TYPES or suffix in {".md", ".markdown"}:
        return _decode_text(file_bytes, warnings)

    if normalized_file_type in _TEXT_FILE_TYPES or suffix == ".txt":
        return _decode_text(file_bytes, warnings)

    raise ValueError(f"Unsupported resume file type: {file_type}")


def _extract_pdf_text(file_bytes: bytes, warnings: list[str]) -> str:
    try:
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            page_texts: list[str] = []
            for page_number, page in enumerate(pdf.pages, start=1):
                page_text = page.extract_text()
                if page_text:
                    page_texts.append(page_text)
                else:
                    warnings.append(
                        f"Page {page_number} did not contain extractable text."
                    )
            return "\n".join(page_texts)
    except Exception as exc:
        warnings.append(f"PDF extraction failed: {exc}")
        return ""


def _extract_docx_text(file_bytes: bytes, warnings: list[str]) -> str:
    try:
        document = Document(io.BytesIO(file_bytes))
    except Exception as exc:
        warnings.append(f"DOCX extraction failed: {exc}")
        return ""

    paragraphs = [paragraph.text for paragraph in document.paragraphs if paragraph.text]
    table_cells = [
        cell.text
        for table in document.tables
        for row in table.rows
        for cell in row.cells
        if cell.text
    ]
    return "\n".join([*paragraphs, *table_cells])


def _decode_text(file_bytes: bytes, warnings: list[str]) -> str:
    try:
        return file_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        warnings.append("Text file was decoded with replacement characters.")
        return file_bytes.decode("utf-8", errors="replace")


def _detect_sections(text: str) -> list[str]:
    detected: list[str] = []
    seen: set[str] = set()

    for line in text.splitlines():
        heading = line.strip().strip("#:").strip().lower()
        if not heading or len(heading) > 64:
            continue

        for section, aliases in _SECTION_ALIASES.items():
            if section in seen:
                continue
            if heading in aliases:
                detected.append(section)
                seen.add(section)

    return detected
