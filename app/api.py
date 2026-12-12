from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from chains import Chain

app = FastAPI(title="Kubernetes Docs Q&A")
chain = Chain()


class Question(BaseModel):
    # too short or too long questions are rejected automatically with HTTP 422
    question: str = Field(min_length=3, max_length=500)


@app.post("/ask")
def ask(question: Question):
    if chain.collection.count() == 0:
        raise HTTPException(status_code=503, detail="Vector store is empty. Run: uv run python app/scraper.py")
    try:
        return chain.answer(question.question)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"LLM call failed: {e}")


@app.get("/health")
def health():
    return {"status": "ok", "chunks": chain.collection.count()}
