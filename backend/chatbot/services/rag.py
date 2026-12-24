import json
import math
import uuid
from pathlib import Path

from chatbot.services.gemini import (
    choose_embedding_provider,
    embed_texts,
    vector_store_path,
)


def _store_file(conversation_id):
    base = Path(vector_store_path())
    base.mkdir(parents=True, exist_ok=True)
    return base / f"conversation_{uuid.UUID(str(conversation_id)).hex}.json"


def _load_records(conversation_id):
    path = _store_file(conversation_id)
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _save_records(conversation_id, records):
    path = _store_file(conversation_id)
    path.write_text(json.dumps(records), encoding="utf-8")


def close_vector_store():
    """No-op for file-backed JSON vector store (kept for API compatibility)."""
    return None


def split_text(text, chunk_size=1200, overlap=180):
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            boundary = text.rfind(" ", start, end)
            if boundary > start + chunk_size // 2:
                end = boundary
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end == len(text):
            break
        start = max(start + 1, end - overlap)
    return chunks


def _embed_with_provider(texts, provider=None, input_type="passage"):
    if provider:
        return embed_texts(texts, provider=provider, input_type=input_type)
    return embed_texts(texts)


def _cosine_distance(a, b):
    if not a or not b or len(a) != len(b):
        return 1.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 1.0
    similarity = max(-1.0, min(1.0, dot / (norm_a * norm_b)))
    return 1.0 - similarity


def index_document(document):
    if not document.conversation_id or not document.extracted_text.strip():
        return
    chunks = split_text(document.extracted_text)
    if not chunks:
        return
    document_id = str(document.id)
    records = [
        rec for rec in _load_records(document.conversation_id)
        if rec.get("document_id") != document_id
    ]
    provider = records[0].get("provider") if records else choose_embedding_provider(chunks)
    for batch_start in range(0, len(chunks), 50):
        batch = chunks[batch_start : batch_start + 50]
        embeddings = _embed_with_provider(
            batch, provider=provider, input_type="passage"
        )
        for offset, (chunk_text, vector) in enumerate(zip(batch, embeddings)):
            index = batch_start + offset
            records.append(
                {
                    "id": f"{document_id}:{index}",
                    "document_id": document_id,
                    "source": document.original_name,
                    "chunk": index,
                    "provider": provider,
                    "document": chunk_text,
                    "embedding": vector,
                }
            )
    _save_records(document.conversation_id, records)


def delete_document_vectors(document):
    if not document.conversation_id or not document.indexed:
        return
    document_id = str(document.id)
    records = _load_records(document.conversation_id)
    filtered = [rec for rec in records if rec.get("document_id") != document_id]
    if len(filtered) != len(records):
        _save_records(document.conversation_id, filtered)


def retrieve_context(conversation_id, question, count=5):
    records = _load_records(conversation_id)
    if not records:
        return "", []
    provider = records[0].get("provider")
    query_embedding = _embed_with_provider(
        [question], provider=provider, input_type="query"
    )[0]
    scored = [
        (_cosine_distance(query_embedding, rec.get("embedding") or []), rec)
        for rec in records
    ]
    scored.sort(key=lambda item: item[0])
    top = scored[: min(count, len(scored))]

    sources = []
    excerpts = []
    for distance, rec in top:
        excerpts.append(f"[{rec['source']}]\n{rec['document']}")
        source = {
            "name": rec["source"],
            "chunk": rec["chunk"],
            "distance": round(float(distance), 4),
        }
        if source not in sources:
            sources.append(source)
    return "\n\n".join(excerpts), sources
