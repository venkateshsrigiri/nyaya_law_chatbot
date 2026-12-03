"""
ingest_all.py — One-shot setup script.

Run this ONCE after `docker compose up -d` to:
  1. Create the PostgreSQL table + FTS index
  2. Insert all pre-parsed JSON datasets (BNS, BNSS, Constitution, Contract Act)
  3. Parse remaining PDFs (IPC, IT Act, RTI, CrPC, Specific Relief Act)
  4. Insert parsed PDFs into PostgreSQL
  5. Insert landmark judgments (Maneka Gandhi, Kesavananda Bharati) as chunks
  6. Create MongoDB indexes for chat history

Usage:
    python ingestion/ingest_all.py

Run from the project root (the folder containing app/ and ingestion/).
"""

import json
import os
import re
import sys

# Allow imports from project root
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db.connection import get_connection, get_mongo_db

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(os.path.dirname(BASE_DIR), "data")
PARSED_DIR = os.path.join(BASE_DIR, "parsed")  # pre-parsed PDF output (see build_parsed.py)


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


# ══════════════════════════════════════════════════════════════════════════════
# STEP 1 — PostgreSQL: create table + GIN index
# ══════════════════════════════════════════════════════════════════════════════

def setup_postgres(conn):
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS legal_documents (
            id              SERIAL PRIMARY KEY,
            law_name        TEXT NOT NULL,
            section_number  TEXT,
            title           TEXT,
            content         TEXT NOT NULL,
            source_file     TEXT,
            created_at      TIMESTAMP DEFAULT NOW()
        );
    """)
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_legal_fts
        ON legal_documents
        USING GIN(to_tsvector('english', content));
    """)
    conn.commit()
    cur.close()
    print("✅ PostgreSQL table + FTS index ready.")


# ══════════════════════════════════════════════════════════════════════════════
# STEP 2 — Insert pre-parsed JSON files
# ══════════════════════════════════════════════════════════════════════════════

JSON_DATASETS = [
    {
        "file": "bns_sections.json",
        "law_name": "BNS",
        "source": "bns.pdf",
        "text_key": "text",
    },
    {
        "file": "bnss_sections.json",
        "law_name": "BNSS",
        "source": "bnss.pdf",
        "text_key": "text",
    },
    {
        "file": "constitution_articles_clean.json",
        "law_name": "Constitution",
        "source": "constitution.pdf",
        "text_key": "text",
    },
    {
        "file": "contract_sections.json",
        "law_name": "Contract Act",
        "source": "Indian contracr act.pdf",
        "text_key": "text",
    },
]


def already_ingested(conn, law_name: str) -> bool:
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM legal_documents WHERE law_name = %s", (law_name,))
    count = cur.fetchone()[0]
    cur.close()
    return count > 0


def insert_json_dataset(conn, law_name, source, items, text_key="text"):
    if already_ingested(conn, law_name):
        print(f"  ⏭  {law_name}: already in DB, skipping.")
        return 0

    cur = conn.cursor()
    count = 0
    for item in items:
        content = item.get(text_key, "").strip()
        if not content or len(content) < 15:
            continue
        cur.execute("""
            INSERT INTO legal_documents (law_name, section_number, title, content, source_file)
            VALUES (%s, %s, %s, %s, %s)
        """, (
            law_name,
            item.get("section_number", ""),
            item.get("title", ""),
            content,
            source,
        ))
        count += 1
    conn.commit()
    cur.close()
    return count


def ingest_json_datasets(conn):
    print("\n── Inserting pre-parsed JSON datasets ──")
    for ds in JSON_DATASETS:
        path = os.path.join(BASE_DIR, ds["file"])
        if not os.path.exists(path):
            print(f"  ⚠️  Not found: {path}, skipping.")
            continue
        with open(path, encoding="utf-8") as f:
            items = json.load(f)
        n = insert_json_dataset(conn, ds["law_name"], ds["source"], items, ds["text_key"])
        if n:
            print(f"  ✅ {ds['law_name']}: {n} sections inserted.")


# ══════════════════════════════════════════════════════════════════════════════
# STEP 3 — Parse remaining PDFs
# ══════════════════════════════════════════════════════════════════════════════

SECTION_RE = re.compile(
    r"^(?:Section\s+)?(\d+[A-Z]?)\s*[.\-]\s+(.*)", re.IGNORECASE
)


def _ensure_pdfplumber():
    try:
        import pdfplumber
        return pdfplumber
    except ImportError:
        import subprocess
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pdfplumber", "-q"])
        import pdfplumber
        return pdfplumber


def parse_pdf_sections(pdf_path: str) -> list:
    """Generic section extractor for standard Indian law PDFs."""
    pdfplumber = _ensure_pdfplumber()
    sections = []
    current_section = None
    current_title = ""
    current_text = []

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            for line in text.split("\n"):
                line = line.strip()
                if not line or len(line) < 3:
                    continue
                m = SECTION_RE.match(line)
                if m:
                    if current_section and current_text:
                        sections.append({
                            "section_number": current_section,
                            "title": current_title,
                            "text": " ".join(current_text).strip(),
                        })
                    current_section = m.group(1)
                    rest = m.group(2).strip()
                    if len(rest) < 80 and rest and rest[0].isupper():
                        current_title = rest
                        current_text = []
                    else:
                        current_title = ""
                        current_text = [rest]
                elif current_section:
                    current_text.append(line)

    if current_section and current_text:
        sections.append({
            "section_number": current_section,
            "title": current_title,
            "text": " ".join(current_text).strip(),
        })

    return sections


PDF_LAWS = [
    {
        "pdf": "IPC_186045.pdf",
        "law_name": "IPC",
        "source": "IPC_186045.pdf",
    },
    {
        "pdf": "Information Technology Act, 2000 (21 of 2000).pdf",
        "law_name": "IT Act",
        "source": "Information Technology Act, 2000 (21 of 2000).pdf",
    },
    {
        "pdf": "RTI-Act_English.pdf",
        "law_name": "RTI Act",
        "source": "RTI-Act_English.pdf",
    },
    {
        "pdf": "THE CODE OF CRIMINAL PROCEDURE, 1973.pdf",
        "law_name": "CrPC",
        "source": "THE CODE OF CRIMINAL PROCEDURE, 1973.pdf",
    },
    {
        "pdf": "Specific relief act.pdf",
        "law_name": "Specific Relief Act",
        "source": "Specific relief act.pdf",
    },
]


def ingest_pdf_laws(conn):
    print("\n── Parsing and inserting PDF-based laws ──")
    for law in PDF_LAWS:
        if already_ingested(conn, law["law_name"]):
            print(f"  ⏭  {law['law_name']}: already in DB, skipping.")
            continue

        cache = os.path.join(PARSED_DIR, _slug(law["law_name"]) + ".json")
        pdf_path = os.path.join(DATA_DIR, law["pdf"])
        try:
            if os.path.exists(cache):
                with open(cache, encoding="utf-8") as f:
                    sections = json.load(f)
            elif os.path.exists(pdf_path):
                print(f"  Parsing {law['pdf']} ...")
                sections = parse_pdf_sections(pdf_path)
            else:
                print(f"  ⚠️  PDF not found: {pdf_path}, skipping.")
                continue
            n = insert_json_dataset(conn, law["law_name"], law["source"], sections)
            print(f"  ✅ {law['law_name']}: {n} sections inserted.")
        except Exception as e:
            print(f"  ❌ {law['law_name']} failed: {e}")


# ══════════════════════════════════════════════════════════════════════════════
# STEP 4 — Landmark judgments (chunked from PDF)
# ══════════════════════════════════════════════════════════════════════════════

JUDGMENTS = [
    {
        "pdf": "maneka gandhi.pdf",
        "law_name": "Landmark Judgment",
        "section_number": "Maneka Gandhi v UOI (1978)",
        "title": "Maneka Gandhi v Union of India — Article 21 & Personal Liberty",
        "source": "maneka gandhi.pdf",
        "max_pages": 30,
    },
    {
        "pdf": "Suprme-Court-Judgement_-Kesavananda-Bharati-v-State-of-Kerala-1973.pdf",
        "law_name": "Landmark Judgment",
        "section_number": "Kesavananda Bharati v State of Kerala (1973)",
        "title": "Kesavananda Bharati — Basic Structure Doctrine",
        "source": "Kesavananda Bharati.pdf",
        "max_pages": 30,
    },
]


def judgment_chunks():
    """Yield chunk rows for the landmark judgments (needs pdfplumber)."""
    pdfplumber = _ensure_pdfplumber()
    for j in JUDGMENTS:
        pdf_path = os.path.join(DATA_DIR, j["pdf"])
        if not os.path.exists(pdf_path):
            continue
        with pdfplumber.open(pdf_path) as pdf:
            full_text = "\n".join((p.extract_text() or "") for p in pdf.pages[: j["max_pages"]]).strip()
        for i in range(0, min(len(full_text), 15000), 1500):
            chunk = full_text[i: i + 1500].strip()
            if len(chunk) >= 100:
                yield {"section_number": j["section_number"], "title": j["title"],
                       "content": chunk, "source": j["source"]}


def ingest_landmark_judgments(conn):
    print("\n── Inserting landmark judgments ──")

    # Check if any landmark judgments already exist
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM legal_documents WHERE law_name = 'Landmark Judgment'")
    if cur.fetchone()[0] > 0:
        cur.close()
        print("  ⏭  Landmark judgments: already in DB, skipping.")
        return
    cur.close()

    cache = os.path.join(PARSED_DIR, "landmark_judgments.json")
    if os.path.exists(cache):
        with open(cache, encoding="utf-8") as f:
            rows = json.load(f)
        cur = conn.cursor()
        for r in rows:
            cur.execute("""
                INSERT INTO legal_documents (law_name, section_number, title, content, source_file)
                VALUES (%s, %s, %s, %s, %s)
            """, ("Landmark Judgment", r["section_number"], r["title"], r["content"], r["source"]))
        conn.commit()
        cur.close()
        print(f"  ✅ Landmark judgments: {len(rows)} chunks inserted (from cache).")
        return

    cur = conn.cursor()
    total = 0
    for j in JUDGMENTS:
        pdf_path = os.path.join(DATA_DIR, j["pdf"])
        if not os.path.exists(pdf_path):
            print(f"  ⚠️  Not found: {pdf_path}, skipping.")
            continue

        pdfplumber = _ensure_pdfplumber()
        print(f"  Reading {j['pdf']} ...")
        text_parts = []
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages[: j["max_pages"]]:
                t = page.extract_text() or ""
                text_parts.append(t)

        full_text = "\n".join(text_parts).strip()
        if not full_text:
            continue

        chunk_size = 1500
        count = 0
        for i in range(0, min(len(full_text), 15000), chunk_size):
            chunk = full_text[i: i + chunk_size].strip()
            if len(chunk) < 100:
                continue
            cur.execute("""
                INSERT INTO legal_documents (law_name, section_number, title, content, source_file)
                VALUES (%s, %s, %s, %s, %s)
            """, (j["law_name"], j["section_number"], j["title"], chunk, j["source"]))
            count += 1

        total += count
        print(f"  ✅ {j['section_number']}: {count} chunks inserted.")

    conn.commit()
    cur.close()
    if total:
        print(f"  ✅ Total landmark chunks: {total}")


# ══════════════════════════════════════════════════════════════════════════════
# STEP 5 — MongoDB: create indexes for chat history
# ══════════════════════════════════════════════════════════════════════════════

def setup_mongo():
    print("\n── Setting up MongoDB ──")
    try:
        db = get_mongo_db()
        if db is None:
            print("  ⚠️  MongoDB not reachable, skipping.")
            return
        db.chat_history.create_index("timestamp")
        db.chat_history.create_index("question")
        print("  ✅ MongoDB indexes created on chat_history.")
    except Exception as e:
        print(f"  ⚠️  MongoDB setup failed: {e}")


# ══════════════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════════════

def run_ingestion(conn):
    """Create the table and load every dataset that isn't in the DB yet."""
    setup_postgres(conn)
    ingest_json_datasets(conn)
    ingest_pdf_laws(conn)
    ingest_landmark_judgments(conn)
    setup_mongo()


if __name__ == "__main__":
    print("=" * 60)
    print("  Nyaya Law Chatbot — Full Ingestion")
    print("=" * 60)

    try:
        conn = get_connection()
        print("✅ Connected to PostgreSQL.")
    except Exception as e:
        print(f"❌ Cannot connect to PostgreSQL: {e}")
        print("\nMake sure Docker containers are running:")
        print("  docker compose up -d")
        sys.exit(1)

    run_ingestion(conn)

    # Final count
    cur = conn.cursor()
    cur.execute("SELECT law_name, COUNT(*) FROM legal_documents GROUP BY law_name ORDER BY law_name")
    rows = cur.fetchall()
    cur.close()
    conn.close()

    print("\n── Final section counts in PostgreSQL ──")
    total = 0
    for law, count in rows:
        print(f"  {law:<25} {count:>5} sections")
        total += count
    print(f"  {'TOTAL':<25} {total:>5} sections")

    print("\n✅ Ingestion complete! Now run:")
    print("   uvicorn app.main:app --reload")
    print("   Open http://localhost:8000")
