"""
ranking_service.py — Re-ranks a list of section dicts returned by retrieval_service.

Input: list of dicts with keys: law, section, title (optional), content, score
Output: top-k re-ranked list
"""

LAW_PRIORITY = {
    "BNS": 5,
    "IPC": 4,
    "BNSS": 4,
    "Constitution": 4,
    "CrPC": 3,
    "Contract Act": 3,
    "IT Act": 3,
    "RTI Act": 3,
    "Specific Relief Act": 2,
    "Landmark Judgment": 2,
}


def rank_sections(sections: list, query: str, top_k: int = 5) -> list:
    """Re-rank retrieved sections using keyword overlap + law priority."""
    query_words = set(query.lower().split())

    for s in sections:
        content = s.get("content", "").lower()
        title = s.get("title", "").lower() or ""
        law = s.get("law", "")

        # Keyword overlap score
        word_score = sum(2 for w in query_words if w in content)
        word_score += sum(3 for w in query_words if title and w in title)

        # Law priority boost
        law_score = LAW_PRIORITY.get(law, 0)

        # Combine with existing FTS score
        fts_score = float(s.get("score", 0))
        s["score"] = fts_score + word_score + law_score

    sections.sort(key=lambda x: x["score"], reverse=True)
    return sections[:top_k]
