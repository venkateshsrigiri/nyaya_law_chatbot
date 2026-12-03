from fastapi import APIRouter
from app.models.request_models import LegalQuery
from app.services.retrieval_service import retrieve_sections
from app.services.answer_service import generate_answer
from app.db.connection import get_connection, get_mongo_db
import os
from datetime import datetime, timezone

router = APIRouter()


@router.get("/health")
def health_check():
    result = {"status": "ok"}

    # PostgreSQL
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM legal_documents")
        total = cur.fetchone()[0]
        cur.close()
        conn.close()
        result["total_sections"] = total
        result["postgres"] = "connected"
    except Exception as e:
        result["postgres"] = f"error: {e}"
        result["total_sections"] = 0

    # MongoDB
    try:
        db = get_mongo_db()
        if db is not None:
            db.client.admin.command("ping")
            result["mongo"] = "connected"
        else:
            result["mongo"] = "unavailable"
    except Exception as e:
        result["mongo"] = f"error: {e}"

    # AI mode — check Groq key
    api_key = os.environ.get("GROQ_API_KEY", "")
    result["ai_mode"] = "Groq AI enabled" if api_key else "AI disabled (set GROQ_API_KEY)"

    return result


@router.post("/ask")
def ask_question(payload: LegalQuery):
    sections = retrieve_sections(payload.question)
    answer = generate_answer(payload.question, sections)

    for s in sections:
        s["preview"] = s.get("content", "")[:200]

    # Save to MongoDB
    try:
        db = get_mongo_db()
        if db is not None:
            db.chat_history.insert_one({
                "question": payload.question,
                "answer": answer,
                "sources": [
                    {"law": s["law"], "section": s["section"], "score": s["score"]}
                    for s in sections
                ],
                "timestamp": datetime.now(timezone.utc),
            })
    except Exception as e:
        print(f"[MongoDB] Failed to save: {e}")

    return {
        "question": payload.question,
        "answer": answer,
        "sources": sections,
    }


@router.get("/history")
def get_history(limit: int = 20):
    try:
        db = get_mongo_db()
        if db is None:
            return {"history": [], "error": "MongoDB unavailable"}
        docs = list(
            db.chat_history.find({}, {"_id": 0})
            .sort("timestamp", -1)
            .limit(limit)
        )
        for d in docs:
            if "timestamp" in d:
                d["timestamp"] = d["timestamp"].isoformat()
        return {"history": docs}
    except Exception as e:
        return {"history": [], "error": str(e)}