from fastapi import FastAPI
from pydantic import BaseModel
from app.rag import ingest_brand_texts
from app.graph import orchestrator_graph

app = FastAPI(title="Agent Orchestrator Service")


class BrandIngestRequest(BaseModel):
    texts: list[str]
    source: str = "brand_guidelines"


class OrchestrateRequest(BaseModel):
    topic: str
    platform: str = "x"
    tone: str = "witty"
    target_audience: str = "developers"


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/v1/brand/ingest")
def ingest_brand(req: BrandIngestRequest):
    count = ingest_brand_texts(req.texts, req.source)
    return {"ingested_chunks": count, "source": req.source}


@app.post("/api/v1/orchestrate")
def orchestrate(req: OrchestrateRequest):
    initial_state = {
        "topic": req.topic,
        "platform": req.platform,
        "tone": req.tone,
        "target_audience": req.target_audience,
        "brand_context": [],
        "research_notes": "",
        "draft": "",
        "formatted_post": "",
        "critic_approved": False,
        "critic_feedback": "",
        "revision_count": 0,
        "trace": [],
    }
    result = orchestrator_graph.invoke(initial_state)
    return {
        "platform": result["platform"],
        "final_post": result["formatted_post"],
        "critic_approved": result["critic_approved"],
        "critic_feedback": result["critic_feedback"],
        "revision_count": result["revision_count"],
        "brand_context_used": result["brand_context"],
        "trace": result["trace"],
    }