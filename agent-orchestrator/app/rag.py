import os
import uuid
from google import genai
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

QDRANT_URL = os.getenv("QDRANT_URL", "http://qdrant:6333")
COLLECTION_NAME = "brand_knowledge"
EMBED_MODEL = "gemini-embedding-001"

genai_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
qdrant = QdrantClient(url=QDRANT_URL)


def _embed(text: str) -> list[float]:
    res = genai_client.models.embed_content(model=EMBED_MODEL, contents=text)
    return res.embeddings[0].values


def _ensure_collection(vector_size: int) -> None:
    existing = [c.name for c in qdrant.get_collections().collections]
    if COLLECTION_NAME not in existing:
        qdrant.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
        )


def ingest_brand_texts(texts: list[str], source: str = "brand_guidelines") -> int:
    if not texts:
        return 0
    first_vec = _embed(texts[0])
    _ensure_collection(len(first_vec))

    points = []
    for idx, chunk in enumerate(texts):
        vec = first_vec if idx == 0 else _embed(chunk)
        points.append(
            PointStruct(
                id=str(uuid.uuid4()),
                vector=vec,
                payload={"text": chunk, "source": source},
            )
        )
    qdrant.upsert(collection_name=COLLECTION_NAME, points=points)
    return len(points)


def retrieve_brand_context(query: str, limit: int = 3) -> list[str]:
    existing = [c.name for c in qdrant.get_collections().collections]
    if COLLECTION_NAME not in existing:
        return []
    query_vec = _embed(query)
    results = qdrant.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vec,
        limit=limit,
    )
    return [hit.payload["text"] for hit in results.points if hit.payload]