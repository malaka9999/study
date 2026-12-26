"""Local PDF attachment storage and smart folder scanner for Papers Library."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from config import PAPERS_DIR

YEAR_RE = re.compile(r"(?<!\d)(19\d{2}|20\d{2})(?!\d)")
PAPER_NO_RE = re.compile(r"(?:paper|part|(?<![a-z])p)\s*[-_.]?\s*(i{1,2}|[12])(?![a-z0-9])", re.IGNORECASE)

SUBJECT_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("Pure Mathematics", ("pure math", "pure_math", "pure", "calculus", "algebra", "trigonometry")),
    ("Applied Mathematics", ("applied math", "applied_math", "applied", "mechanics", "statics", "dynamics")),
    ("Physics", ("physics", "phy", "optics", "waves", "electronics", "thermal")),
    ("ICT", ("ict", "computing", "database", "sql", "network", "programming", "python")),
]

TEACHER_KEYWORDS = ("teacher", "class", "mock", "model", "revision", "term", "sir", "miss", "mrs", "mr", "tute")
PAST_KEYWORDS = ("past", "al ", "a-l", "a_l", "gce", "national", "exam")


@dataclass
class ScannedPdfCandidate:
    source_path: str
    relative_path: str
    paper_name: str
    subject_id: str | None
    subject_name: str
    category: str | None  # "past" | "teacher" | None when ambiguous
    year: int | None
    paper_number: str
    is_ambiguous: bool
    reasons: list[str] = field(default_factory=list)


def scan_pdf_folder(folder_path: str | Path, subjects: list[dict[str, Any]]) -> list[ScannedPdfCandidate]:
    """Recursively scan a folder for PDFs and infer subject, category, year, and paper number.

    Only marks files as ambiguous when the subject or category cannot be inferred
    confidently from the folder path or filename.
    """
    root = Path(folder_path)
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(f"Folder not found: {root}")

    subject_by_name = {str(s["name"]).lower(): s for s in subjects}
    results: list[ScannedPdfCandidate] = []

    for pdf in sorted(root.rglob("*.pdf")):
        rel = pdf.relative_to(root).as_posix()
        haystack = f"{rel} {pdf.stem}".lower()

        # Infer subject
        detected_subject: dict[str, Any] | None = None
        for canonical_name, keywords in SUBJECT_KEYWORDS:
            if any(kw in haystack for kw in keywords):
                detected_subject = subject_by_name.get(canonical_name.lower())
                if detected_subject:
                    break
        if detected_subject is None:
            for subj in subjects:
                if str(subj["name"]).lower() in haystack:
                    detected_subject = subj
                    break

        # Infer category (past vs teacher)
        detected_category: str | None = None
        year_match = YEAR_RE.search(haystack)
        year = int(year_match.group(1)) if year_match else None

        is_teacher = any(kw in haystack for kw in TEACHER_KEYWORDS)
        is_past = any(kw in haystack for kw in PAST_KEYWORDS)

        if is_teacher and not is_past:
            detected_category = "teacher"
        elif is_past and not is_teacher:
            detected_category = "past"
        elif year and not is_teacher:
            detected_category = "past"

        paper_match = PAPER_NO_RE.search(pdf.stem)
        paper_number = ""
        if paper_match:
            token = paper_match.group(1).upper()
            paper_number = "Paper I" if token in ("1", "I") else "Paper II"

        reasons: list[str] = []
        if detected_subject is None:
            reasons.append("Subject unclear")
        if detected_category is None:
            reasons.append("Category unclear (Past vs Teacher)")

        clean_name = re.sub(r"[_]+", " ", pdf.stem).strip()
        results.append(
            ScannedPdfCandidate(
                source_path=str(pdf),
                relative_path=rel,
                paper_name=clean_name or pdf.name,
                subject_id=detected_subject["id"] if detected_subject else None,
                subject_name=str(detected_subject["name"]) if detected_subject else "Unknown",
                category=detected_category,
                year=year,
                paper_number=paper_number,
                is_ambiguous=bool(reasons),
                reasons=reasons,
            )
        )

    return results


class PdfService:
    def __init__(self, storage_dir: Path | None = None) -> None:
        self.storage_dir = storage_dir or PAPERS_DIR
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    def store_pdf(self, source_path: str | Path, category: str) -> str:
        """Copy an external PDF into the local app folder and return its stored path."""
        src = Path(source_path)
        if not src.exists():
            raise FileNotFoundError(f"PDF file not found: {src}")
        if src.suffix.lower() != ".pdf":
            raise ValueError("Only PDF files (.pdf) can be attached.")

        cat_dir = self.storage_dir / ("past" if category == "past" else "teacher")
        cat_dir.mkdir(parents=True, exist_ok=True)
        safe_stem = "".join(ch for ch in src.stem if ch.isalnum() or ch in ("-", "_", " ")).strip()[:48]
        dest = cat_dir / f"{safe_stem or 'paper'}_{uuid.uuid4().hex[:6]}.pdf"
        shutil.copy2(src, dest)
        return str(dest)

    @staticmethod
    def store_attachment(source_path: str | Path, kind: str = "pdf") -> str:
        """Copy a question PDF or image attachment into local app storage."""
        from config import QUESTION_ATTACHMENTS_DIR

        src = Path(source_path)
        if not src.exists():
            raise FileNotFoundError(f"Attachment not found: {src}")
        allowed = {".pdf"} if kind == "pdf" else {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
        if src.suffix.lower() not in allowed:
            raise ValueError(f"Unsupported file type: {src.suffix}")
        dest_dir = QUESTION_ATTACHMENTS_DIR / ("pdfs" if kind == "pdf" else "images")
        dest_dir.mkdir(parents=True, exist_ok=True)
        safe_stem = "".join(ch for ch in src.stem if ch.isalnum() or ch in ("-", "_", " ")).strip()[:48]
        dest = dest_dir / f"{safe_stem or 'question'}_{uuid.uuid4().hex[:6]}{src.suffix.lower()}"
        shutil.copy2(src, dest)
        return str(dest)

    @staticmethod
    def open_pdf(pdf_path: str) -> None:
        """Open a locally stored PDF using the OS default viewer."""
        PdfService.open_file(pdf_path)

    @staticmethod
    def open_file(file_path: str) -> None:
        """Open any locally stored PDF or image attachment with the OS default viewer."""
        path = Path(file_path)
        if not file_path or not path.exists():
            raise FileNotFoundError("Attached file could not be found on disk.")
        if sys.platform.startswith("win"):
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
