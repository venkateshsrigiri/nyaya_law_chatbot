"""
build_parsed.py — parse the PDF laws once and save them as JSON in ingestion/parsed/.

The deployed server loads these JSON files instead of parsing PDFs, which keeps
startup fast and memory low. Re-run this only if you add or change a PDF:

    python ingestion/build_parsed.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ingestion.ingest_all import (DATA_DIR, PARSED_DIR, PDF_LAWS, _slug,
                                  judgment_chunks, parse_pdf_sections)

os.makedirs(PARSED_DIR, exist_ok=True)
for law in PDF_LAWS:
    sections = parse_pdf_sections(os.path.join(DATA_DIR, law["pdf"]))
    out = os.path.join(PARSED_DIR, _slug(law["law_name"]) + ".json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(sections, f, ensure_ascii=False)
    print(f"{law['law_name']}: {len(sections)} sections -> {out}")

rows = list(judgment_chunks())
with open(os.path.join(PARSED_DIR, "landmark_judgments.json"), "w", encoding="utf-8") as f:
    json.dump(rows, f, ensure_ascii=False)
print(f"Landmark judgments: {len(rows)} chunks")
