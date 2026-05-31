from __future__ import annotations

import uuid
from pathlib import Path

from docx import Document
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models import Resume, User
from app.services.parsing import extract_and_update_resume_text, extract_resume_text


def test_extract_resume_text_from_pdf_sample(tmp_path: Path) -> None:
    sample = tmp_path / "resume.pdf"
    sample.write_bytes(_sample_pdf_bytes("SUMMARY", "Experienced Python developer"))

    result = extract_resume_text(
        sample.read_bytes(),
        "application/pdf",
        sample.name,
    )

    assert "SUMMARY" in result.text
    assert "Experienced Python developer" in result.text
    assert result.character_count == len(result.text)
    assert result.detected_sections == ["summary"]
    assert result.extraction_warnings == []


def test_extract_resume_text_from_docx_sample(tmp_path: Path) -> None:
    sample = tmp_path / "resume.docx"
    document = Document()
    document.add_paragraph("EXPERIENCE")
    document.add_paragraph("Built FastAPI services")
    document.save(sample)

    result = extract_resume_text(
        sample.read_bytes(),
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        sample.name,
    )

    assert result.text == "EXPERIENCE\nBuilt FastAPI services"
    assert result.detected_sections == ["experience"]
    assert result.extraction_warnings == []


def test_extract_resume_text_from_markdown_sample(tmp_path: Path) -> None:
    sample = tmp_path / "resume.md"
    sample.write_text("# Skills\n\nPython   FastAPI\n", encoding="utf-8")

    result = extract_resume_text(sample.read_bytes(), "text/markdown", sample.name)

    assert result.text == "# Skills\nPython FastAPI"
    assert result.detected_sections == ["skills"]


def test_extract_resume_text_from_txt_sample(tmp_path: Path) -> None:
    sample = tmp_path / "resume.txt"
    sample.write_text("Education\r\n\r\nBS Computer Science", encoding="utf-8")

    result = extract_resume_text(sample.read_bytes(), "text/plain", sample.name)

    assert result.text == "Education\nBS Computer Science"
    assert result.detected_sections == ["education"]


def test_extract_and_update_resume_text_sets_raw_text() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    try:
        with Session(engine) as session:
            user = User(id=uuid.uuid4(), display_name="Candidate")
            resume = Resume(
                user=user,
                original_filename="resume.txt",
                file_path="resume.txt",
                file_type="text/plain",
                content_hash="hash",
            )
            session.add_all([user, resume])
            session.flush()

            result = extract_and_update_resume_text(
                session,
                resume,
                b"Summary\nBackend engineer",
            )
            session.commit()

            saved_resume = session.get(Resume, resume.id)

            assert result.text == "Summary\nBackend engineer"
            assert saved_resume is not None
            assert saved_resume.raw_text == result.text
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def _sample_pdf_bytes(*lines: str) -> bytes:
    text_operations = [
        "BT",
        "/F1 12 Tf",
        "72 720 Td",
        f"({_escape_pdf_text(lines[0])}) Tj",
    ]
    for line in lines[1:]:
        text_operations.extend(["0 -18 Td", f"({_escape_pdf_text(line)}) Tj"])
    text_operations.append("ET")
    stream = "\n".join(text_operations).encode("ascii")

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n"
        + stream
        + b"\nendstream",
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode("ascii"))
        pdf.extend(obj)
        pdf.extend(b"\nendobj\n")

    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    return bytes(pdf)


def _escape_pdf_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
