"""Read labeled estimate fields from French repair documents, with source locations."""

import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader


@dataclass(frozen=True)
class DocumentField:
    key: str
    text: str
    page: int | None
    line: int


_LABELS = {
    "montant total ttc": "quote_amount_eur",
    "date du devis": "quote_date",
    "zone": "repair_zone",
}


def read_estimate_fields(path: Path) -> list[DocumentField]:
    """Return the source text for each labeled field, preserving partial extractions."""
    if path.suffix.lower() == ".pdf":
        reader = PdfReader(path)
        pages = ((number, page.extract_text()) for number, page in enumerate(reader.pages, 1))
    elif path.suffix.lower() == ".txt":
        pages = [(None, path.read_text(encoding="utf-8-sig"))]
    else:
        raise ValueError(f"Unsupported repair estimate format: {path.suffix}")

    fields = []
    for page_number, text in pages:
        for line_number, line in enumerate(text.splitlines(), 1):
            label, separator, value = line.partition(":")
            key = _LABELS.get(" ".join(label.casefold().split()))
            value = value.strip()
            if separator and key and value:
                if key == "quote_amount_eur" and not re.search(r"(?:\bEUR|€)\s*$", value, re.I):
                    continue
                fields.append(DocumentField(key, value, page_number, line_number))
    return fields
