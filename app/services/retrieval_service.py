import psycopg2
import psycopg2.extras
from app.db.connection import get_connection
from app.services.ranking_service import rank_sections

SYNONYMS = {
    "hit": ["hurt", "assault", "force", "bodily"],
    "beat": ["hurt", "assault", "grievous", "injury"],
    "attack": ["assault", "hurt", "force", "grievous"],
    "kill": ["murder", "homicide", "death", "intentional"],
    "murder": ["homicide", "death", "intentional", "culpable"],
    "rape": ["sexual", "penetration", "consent", "modesty"],
    "molest": ["modesty", "sexual", "indecent"],
    "steal": ["theft", "dishonestly", "movable", "property"],
    "rob": ["robbery", "theft", "force", "property"],
    "cheat": ["cheating", "fraud", "dishonest", "deceive"],
    "fraud": ["cheating", "dishonestly", "deception", "misrepresentation"],
    "extort": ["extortion", "wrongful", "fear", "injury"],
    "blackmail": ["extortion", "threat", "fear"],
    "kidnap": ["kidnapping", "abduction", "confinement"],
    "abduct": ["abduction", "kidnapping", "minor"],
    "threaten": ["threat", "intimidation", "fear", "harm"],
    "stalk": ["stalking", "harassment", "following"],
    "hack": ["computer", "unauthorized", "cybercrime"],
    "defame": ["defamation", "reputation", "imputation", "publication"],
    "contract": ["agreement", "offer", "acceptance", "consideration"],
    "breach": ["breach", "damages", "nonperformance"],
    "sue": ["damages", "remedy", "compensation"],
    "right": ["fundamental", "article", "freedom", "liberty"],
    "arrest": ["detention", "custody", "procedure"],
    "bail": ["detention", "custody", "release", "surety"],
    "police": ["cognizable", "investigation", "arrest", "report"],
    "fir": ["information", "cognizable", "complaint"],
    "divorce": ["marriage", "dissolution", "matrimonial"],
    "dowry": ["harassment", "cruelty", "matrimonial"],
    "domestic": ["cruelty", "household", "matrimonial", "violence"],
    "cyber": ["computer", "network", "electronic", "unauthorized"],
    "data": ["electronic", "record", "information", "privacy"],
    "privacy": ["personal", "information", "electronic"],
    "rti": ["information", "public", "authority", "disclosure"],
    "trial": ["court", "magistrate", "procedure", "cognizable"],
    "warrant": ["arrest", "detention", "magistrate"],
    "summon": ["court", "magistrate", "appearance", "notice"],
    "complaint": ["magistrate", "cognizable", "police"],
    "bribe": ["corruption", "servant", "gratification"],
    "forgery": ["false", "document", "fabricate", "fraudulent"],
    "riot": ["unlawful", "assembly", "force", "violence"],
    "trespass": ["criminal", "trespass", "property", "unlawful"],
    "consumer": ["goods", "services", "deficiency", "complaint"],
    "injunction": ["relief", "restraint", "mandatory"],
    "maneka": ["article", "liberty", "passport", "procedure"],
    "kesavananda": ["basic", "structure", "constitution", "amendment"],
}

STOP_WORDS = {
    "the","a","an","is","are","was","were","what","if","i","my","me","do",
    "does","can","will","how","who","when","where","why","someone","person",
    "this","that","it","he","she","they","we","of","in","on","at","to",
    "for","with","by","from","about","under","would","could","should","has","have",
    "case","give","tell","explain","describe","please","need","want","know",
}

def expand_query(query: str) -> list:
    """Extract single-word terms only — no phrases — safe for to_tsquery."""
    words = query.lower().replace("?","").replace(",","").replace(".","").split()
    expanded = set()
    for word in words:
        if word in STOP_WORDS or len(word) < 3:
            continue
        expanded.add(word)
        if word in SYNONYMS:
            # Only add single-word synonyms (no spaces)
            for syn in SYNONYMS[word]:
                if " " not in syn:
                    expanded.add(syn)
        for key in SYNONYMS:
            if key in word:
                for syn in SYNONYMS[key]:
                    if " " not in syn:
                        expanded.add(syn)
    return list(expanded)


def retrieve_sections(query: str, top_k: int = 10) -> list:
    terms = expand_query(query)
    conn = get_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
    rows = []

    LAW_SCORE = """
        CASE
            WHEN law_name = 'BNS'                 THEN 4
            WHEN law_name = 'BNSS'                THEN 3
            WHEN law_name = 'IPC'                 THEN 3
            WHEN law_name = 'Constitution'        THEN 3
            WHEN law_name = 'CrPC'                THEN 2
            WHEN law_name = 'Contract Act'        THEN 2
            WHEN law_name = 'IT Act'              THEN 2
            WHEN law_name = 'RTI Act'             THEN 2
            WHEN law_name = 'Specific Relief Act' THEN 1
            WHEN law_name = 'Landmark Judgment'   THEN 1
            ELSE 0
        END
    """

    # Level 1: to_tsquery with OR on single-word terms
    if terms:
        ts_query = " | ".join(terms[:15])
        try:
            cur.execute(f"""
                SELECT law_name, section_number, content,
                       {LAW_SCORE} + ts_rank(to_tsvector('english', content),
                                     to_tsquery('english', %s)) AS score
                FROM legal_documents
                WHERE to_tsvector('english', content) @@ to_tsquery('english', %s)
                ORDER BY score DESC
                LIMIT %s
            """, (ts_query, ts_query, top_k))
            rows = cur.fetchall()
            if rows:
                print(f"[Retrieval] Level 1: {len(rows)} results")
        except Exception as e:
            print(f"[Retrieval] Level 1 failed: {e}")
            conn.rollback()  # ← critical fix

    # Level 2: plainto_tsquery on raw query (safe, handles phrases)
    if not rows:
        try:
            cur.execute(f"""
                SELECT law_name, section_number, content,
                       {LAW_SCORE} + ts_rank(to_tsvector('english', content),
                                     plainto_tsquery('english', %s)) AS score
                FROM legal_documents
                WHERE to_tsvector('english', content) @@ plainto_tsquery('english', %s)
                ORDER BY score DESC
                LIMIT %s
            """, (query, query, top_k))
            rows = cur.fetchall()
            if rows:
                print(f"[Retrieval] Level 2: {len(rows)} results")
        except Exception as e:
            print(f"[Retrieval] Level 2 failed: {e}")
            conn.rollback()  # ← critical fix

    # Level 3: ILIKE on each term individually
    if not rows and terms:
        try:
            conditions = " OR ".join(["content ILIKE %s"] * len(terms))
            values = [f"%{t}%" for t in terms]
            cur.execute(f"""
                SELECT law_name, section_number, content, 1.0 AS score
                FROM legal_documents
                WHERE {conditions}
                LIMIT %s
            """, values + [top_k])
            rows = cur.fetchall()
            if rows:
                print(f"[Retrieval] Level 3: {len(rows)} results")
        except Exception as e:
            print(f"[Retrieval] Level 3 failed: {e}")
            conn.rollback()  # ← critical fix

    # Level 4: single-word fallback
    if not rows:
        for term in terms:
            if len(term) < 4:
                continue
            try:
                cur.execute("""
                    SELECT law_name, section_number, content, 0.5 AS score
                    FROM legal_documents
                    WHERE content ILIKE %s
                    LIMIT %s
                """, (f"%{term}%", top_k))
                rows = cur.fetchall()
                if rows:
                    print(f"[Retrieval] Level 4 ('{term}'): {len(rows)} results")
                    break
            except Exception as e:
                print(f"[Retrieval] Level 4 failed: {e}")
                conn.rollback()

    cur.close()
    conn.close()

    result = [
        {
            "law": r["law_name"],
            "section": r["section_number"],
            "content": r["content"],
            "score": float(r["score"]),
        }
        for r in rows
    ]
    print(f"[Retrieval] Total: {len(result)} | Query: {query!r} | Terms: {terms}")
    result = rank_sections(result, query, top_k=5)
    return result