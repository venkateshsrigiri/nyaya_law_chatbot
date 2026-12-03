"""
answer_service.py — AI answer generation using Groq (free, no region restrictions).

Set GROQ_API_KEY in your .env file.
Get a free key at https://console.groq.com
"""

import os


def _build_context(sections: list) -> str:
    parts = []
    for i, s in enumerate(sections[:5], 1):
        law = s.get("law", "")
        sec = s.get("section", "")
        content = s.get("content", "")[:800]
        parts.append(f"[{i}] {law} — Section {sec}:\n{content}")
    return "\n\n".join(parts)


def _fallback_answer(question: str, sections: list) -> str:
    if not sections:
        return (
            "⚠️ No relevant legal provision found for your query.\n\n"
            "Try rephrasing with specific terms like 'theft', 'murder', "
            "'contract breach', 'fundamental rights', 'bail', 'FIR', etc."
        )
    best = sections[0]
    lines = [
        f"📋 **{best['law']} — Section {best['section']}**\n",
        best["content"][:600],
        "",
        "---",
        f"💡 This provision is most relevant to your question: *{question}*",
    ]
    if len(sections) > 1:
        lines.append(f"\n🔍 {len(sections) - 1} additional source(s) retrieved — see Sources below.")
    lines.append("\n⚠️ *Set GROQ_API_KEY in .env to enable AI-generated explanations.*")
    return "\n".join(lines)


def generate_answer(question: str, sections: list) -> str:
    if not sections:
        return (
            "⚠️ No relevant legal provision found for your query.\n\n"
            "Try rephrasing with specific terms like 'theft', 'murder', "
            "'contract breach', 'fundamental rights', 'bail', 'FIR', etc."
        )

    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        print("[AnswerService] GROQ_API_KEY not set")
        return _fallback_answer(question, sections)

    try:
        from groq import Groq

        client = Groq(api_key=api_key)
        context = _build_context(sections)

        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are Nyaya, an expert Indian legal assistant. "
                        "You explain Indian law clearly, citing specific sections and acts. "
                        "Be accurate, concise, and helpful. Use plain language a non-lawyer can understand. "
                        "Always cite the specific law and section number. "
                        "If asked about penalties, state them precisely. "
                        "Format with clear paragraphs. Use **bold** for section references."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f'A user asked: "{question}"\n\n'
                        f"The following legal provisions were retrieved from the database:\n\n"
                        f"{context}\n\n"
                        "Based on these provisions, provide a clear, accurate, and helpful answer. "
                        "Cite the specific sections. Explain what the law says and how it applies."
                    ),
                },
            ],
            max_tokens=1024,
            temperature=0.3,
        )
        return response.choices[0].message.content

    except ImportError:
        return _fallback_answer(question, sections) + "\n\n*(Install: `pip install groq`)*"
    except Exception as e:
        print(f"[AnswerService] Groq error: {e}")
        return _fallback_answer(question, sections)