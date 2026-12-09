"""Wczytywanie PDF-ów: jedna strona = jeden Document, z czystym tekstem i metadanymi."""

import re
from dataclasses import dataclass
from pathlib import Path

import pymupdf
from langchain_core.documents import Document

_HYPHEN_BREAK = re.compile(r"(\w)-\n(\w)")  # "przy-\nkład" -> "przykład"
_SPACES = re.compile(r"[ \t ]+")
_MANY_NEWLINES = re.compile(r"\n{3,}")


@dataclass
class LoadedPdf:
    pages: list[Document]  # tylko strony z tekstem
    page_count: int
    title: str | None
    empty_pages: list[int]  # numery stron (od 1) bez warstwy tekstowej


def clean_text(text: str) -> str:
    text = text.replace("\x00", "")  # Postgres nie przyjmie NUL w kolumnie text
    text = _HYPHEN_BREAK.sub(r"\1\2", text)
    text = _SPACES.sub(" ", text)
    text = "\n".join(line.strip() for line in text.splitlines())
    text = _MANY_NEWLINES.sub("\n\n", text)
    return text.strip()


def load_pdf(path: Path) -> LoadedPdf:
    pages: list[Document] = []
    empty: list[int] = []
    with pymupdf.open(path) as doc:
        title = (doc.metadata or {}).get("title") or None
        for index, page in enumerate(doc):
            text = clean_text(page.get_text("text", sort=True))
            if not text:
                empty.append(index + 1)
                continue
            pages.append(Document(page_content=text, metadata={"page": index + 1}))
        return LoadedPdf(pages=pages, page_count=doc.page_count, title=title, empty_pages=empty)
