import uuid
from functools import lru_cache

import chromadb

from chatbot.services.gemini import (
    choose_embedding_provider,
    embed_texts,
    vector_store_path,
)


@lru_cache(maxsize=4)
def _client(path):
    return chromadb.PersistentClient(path=path)


def _collection(conversation_id):
    client = _client(str(vector_store_path()))
    return client.get_or_create_collection(
        name=f"conversation_{uuid.UUID(str(conversation_id)).hex}",
        metadata={"hnsw:space": "cosine"},
    )


def close_vector_store():
    path = str(vector_store_path())
    _client(path).close()
    _client.cache_clear()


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


def _collection_provider(collection):
    if collection.count() == 0:
        return None
    peek = collection.peek(1)
    metadatas = peek.get("metadatas") or []
    if metadatas and isinstance(metadatas[0], dict):
        return metadatas[0].get("provider")
    return None


def _embed_with_provider(texts, provider=None, input_type="passage"):
    if provider:
        return embed_texts(texts, provider=provider, input_type=input_type)
    return embed_texts(texts)


def index_document(document):
    if not document.conversation_id or not document.extracted_text.strip():
        return
    chunks = split_text(document.extracted_text)
    if not chunks:
        return
    collection = _collection(document.conversation_id)
    document_id = str(document.id)
    existing = collection.get(where={"document_id": document_id})
    if existing["ids"]:
        collection.delete(ids=existing["ids"])
    provider = _collection_provider(collection) or choose_embedding_provider(chunks)
    for batch_start in range(0, len(chunks), 50):
        batch = chunks[batch_start : batch_start + 50]
        indices = range(batch_start, batch_start + len(batch))
        metadatas = []
        for index in indices:
            meta = {
                "document_id": document_id,
                "source": document.original_name,
                "chunk": index,
            }
            if provider:
                meta["provider"] = provider
            metadatas.append(meta)
        collection.add(
            ids=[f"{document_id}:{index}" for index in indices],
            documents=batch,
            embeddings=_embed_with_provider(
                batch, provider=provider, input_type="passage"
            ),
            metadatas=metadatas,
        )


def delete_document_vectors(document):
    if not document.conversation_id or not document.indexed:
        return
    collection = _collection(document.conversation_id)
    matches = collection.get(where={"document_id": str(document.id)})
    if matches["ids"]:
        collection.delete(ids=matches["ids"])


def retrieve_context(conversation_id, question, count=5):
    collection = _collection(conversation_id)
    if collection.count() == 0:
        return "", []
    provider = _collection_provider(collection)
    query_embedding = _embed_with_provider(
        [question], provider=provider, input_type="query"
    )[0]
    matches = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(count, collection.count()),
        include=["documents", "metadatas", "distances"],
    )
    documents = matches.get("documents", [[]])[0]
    metadatas = matches.get("metadatas", [[]])[0]
    distances = matches.get("distances", [[]])[0]
    sources = []
    excerpts = []
    for text, metadata, distance in zip(documents, metadatas, distances):
        excerpts.append(f"[{metadata['source']}]\n{text}")
        source = {
            "name": metadata["source"],
            "chunk": metadata["chunk"],
            "distance": round(float(distance), 4),
        }
        if source not in sources:
            sources.append(source)
    return "\n\n".join(excerpts), sources
