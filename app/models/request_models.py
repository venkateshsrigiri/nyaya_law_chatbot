from pydantic import BaseModel


class LegalQuery(BaseModel):
    question: str